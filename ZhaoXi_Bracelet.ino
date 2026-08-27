/*
 * ZhaoXi smart bracelet - XIAO ESP32S3
 * Hardware: INMP441, MAX98357A, MPU6050, MAX30102, SOS button
 *
 * Before uploading, set WIFI_SSID, WIFI_PASSWORD, SERVER_URL,
 * BAIDU_AK, BAIDU_SK and DEEPSEEK_API_KEY below.
 */

#include <Arduino.h>
#include <WiFi.h>
#include <WiFiClientSecure.h>
#include <HTTPClient.h>
#include <ArduinoJson.h>
#include <Wire.h>
#include <Adafruit_MPU6050.h>
#include <Adafruit_Sensor.h>
#include "MAX30105.h"
#include "heartRate.h"
#include <driver/i2s_std.h>
#include <AudioFileSourceHTTPStream.h>
#include <AudioFileSourceBuffer.h>
#include <AudioGeneratorMP3.h>
#include <AudioOutputI2S.h>

// ---------------- User configuration ----------------
const char *WIFI_SSID = "YOUR_WIFI_SSID";
const char *WIFI_PASSWORD = "YOUR_WIFI_PASSWORD";

// Use the LAN IPv4 address of the computer running api_server.py.
// Example: http://192.168.1.20:5000/api/v1/device/report
const char *SERVER_URL = "YOUR_SERVER_URL";
const char *DEVICE_ID = "ZHAOXI_001";
const char *DEVICE_TOKEN = "zhaoxi-demo-token";

const String BAIDU_AK = "YOUR_BAIDU_AK";
const String BAIDU_SK = "YOUR_BAIDU_SK";
const String DEEPSEEK_API_KEY = "YOUR_DEEPSEEK_API_KEY";

// ---------------- Pins ----------------
#define MIC_SCK D1
#define MIC_WS D2
#define MIC_SD D3
#define MIC_I2S_PORT I2S_NUM_0

#define SPK_BCLK D8
#define SPK_LRC D9
#define SPK_DOUT D10

#define I2C_SDA D4
#define I2C_SCL D5
#define SOS_PIN D0

// ---------------- Audio ----------------
constexpr uint32_t SAMPLE_RATE = 16000;
constexpr uint32_t RECORD_SECONDS = 3;
constexpr size_t AUDIO_BUFFER_SIZE = SAMPLE_RATE * 2 * RECORD_SECONDS;
constexpr int VOICE_THRESHOLD = 500;
constexpr uint32_t VOICE_CONFIRM_MS = 30;

uint8_t *recordBuffer = nullptr;
i2s_chan_handle_t microphoneHandle = nullptr;
AudioGeneratorMP3 *mp3 = nullptr;
AudioFileSourceHTTPStream *audioSource = nullptr;
AudioFileSourceBuffer *streamBuffer = nullptr;
AudioOutputI2S *audioOutput = nullptr;

// ---------------- Sensors and shared state ----------------
Adafruit_MPU6050 mpu;
MAX30105 particleSensor;
bool mpuReady = false;
bool heartSensorReady = false;

portMUX_TYPE stateMux = portMUX_INITIALIZER_UNLOCKED;
volatile bool emergencyPending = false;
volatile uint8_t emergencyType = 0;  // 1: SOS, 2: fall
volatile int currentHeartRate = 0;
volatile float currentAcceleration = 9.81f;

constexpr byte RATE_SIZE = 4;
byte rates[RATE_SIZE] = {0};
byte rateIndex = 0;
byte validRateCount = 0;
long lastBeat = 0;

String baiduToken;
uint32_t reportSequence = 0;
uint32_t lastReportMs = 0;
uint32_t lastWiFiAttemptMs = 0;
uint32_t lastBaiduTokenAttemptMs = 0;

// Fall detection: free-fall, then impact, then short stillness.
enum FallState : uint8_t { FALL_IDLE, FALL_FREE_FALL, FALL_IMPACT };
FallState fallState = FALL_IDLE;
uint32_t fallStateStartedMs = 0;
uint32_t bootGraceUntilMs = 0;
uint32_t fallCooldownUntilMs = 0;

// ---------------- Forward declarations ----------------
void sensorMonitorTask(void *parameter);
void initMicrophone();
bool recordAudio();
String recognizeAudio();
String askDeepSeek(const String &question);
bool playBaiduTTS(const String &text, bool interruptible = true);
bool getBaiduToken();
String urlEncode(const String &text);
void connectWiFi();
bool uploadStatus(const char *alertType);
void processEmergency();
void setEmergency(uint8_t type);
bool hasEmergency();
bool clearEmergency(uint8_t expectedType);
void handleSerialTestCommand();
enum FallReply : uint8_t { FALL_REPLY_UNKNOWN, FALL_REPLY_SAFE, FALL_REPLY_HELP };
FallReply classifyFallReply(String reply);
void cleanupAudioStream();

void setup() {
  Serial.begin(115200);
  delay(1000);

  Serial.println("\n==============================================");
  Serial.println("  [ZhaoXi] Smart bracelet starting...");
  Serial.println("==============================================\n");

  recordBuffer = static_cast<uint8_t *>(ps_malloc(AUDIO_BUFFER_SIZE));
  if (recordBuffer == nullptr) {
    recordBuffer = static_cast<uint8_t *>(malloc(AUDIO_BUFFER_SIZE));
  }
  if (recordBuffer == nullptr) {
    Serial.println("FATAL: unable to allocate recording buffer");
    while (true) delay(1000);
  }

  pinMode(SOS_PIN, INPUT_PULLUP);
  Wire.begin(I2C_SDA, I2C_SCL);

  mpuReady = mpu.begin();
  if (!mpuReady) {
    Serial.println("ERROR: MPU6050 not found");
  } else {
    mpu.setAccelerometerRange(MPU6050_RANGE_8_G);
    mpu.setFilterBandwidth(MPU6050_BAND_21_HZ);
    Serial.println("OK: MPU6050 ready");
  }

  heartSensorReady = particleSensor.begin(Wire, I2C_SPEED_FAST);
  if (!heartSensorReady) {
    Serial.println("ERROR: MAX30102 not found");
  } else {
    particleSensor.setup();
    particleSensor.setPulseAmplitudeRed(0x0A);
    particleSensor.setPulseAmplitudeGreen(0);
    Serial.println("OK: MAX30102 ready");
  }

  connectWiFi();

  audioLogger = &Serial;
  audioOutput = new AudioOutputI2S(1);
  audioOutput->SetPinout(SPK_BCLK, SPK_LRC, SPK_DOUT);
  audioOutput->SetGain(0.65);
  mp3 = new AudioGeneratorMP3();

  initMicrophone();
  getBaiduToken();

  bootGraceUntilMs = millis() + 10000;
  xTaskCreatePinnedToCore(
      sensorMonitorTask, "SensorMonitor", 6144, nullptr, 2, nullptr, 1);

  uploadStatus("none");
  Serial.println("\nOK: bracelet monitoring is online\n");
}

void loop() {
  handleSerialTestCommand();

  if (WiFi.status() != WL_CONNECTED && millis() - lastWiFiAttemptMs >= 15000) {
    connectWiFi();
  }

  if (WiFi.status() == WL_CONNECTED && baiduToken.length() == 0 &&
      millis() - lastBaiduTokenAttemptMs >= 30000) {
    lastBaiduTokenAttemptMs = millis();
    getBaiduToken();
  }

  if (hasEmergency()) {
    processEmergency();
    return;
  }

  if (millis() - lastReportMs >= 5000) {
    lastReportMs = millis();
    uploadStatus("none");
  }

  int32_t sample = 0;
  size_t bytesRead = 0;
  esp_err_t result = i2s_channel_read(
      microphoneHandle, &sample, sizeof(sample), &bytesRead, 0);

  if (result != ESP_OK || bytesRead == 0) {
    delay(2);
    return;
  }

  int volume = abs(sample >> 14);
  static uint32_t lastVolumePrintMs = 0;
  static uint32_t voiceStartedMs = 0;

  if (millis() - lastVolumePrintMs >= 1000) {
    Serial.printf("MIC volume: %d\n", volume);
    lastVolumePrintMs = millis();
  }

  if (volume > VOICE_THRESHOLD) {
    if (voiceStartedMs == 0) voiceStartedMs = millis();
  } else {
    voiceStartedMs = 0;
  }

  if (voiceStartedMs != 0 && millis() - voiceStartedMs >= VOICE_CONFIRM_MS) {
    voiceStartedMs = 0;
    Serial.println("Voice interaction triggered");

    if (!recordAudio() || hasEmergency()) return;
    String question = recognizeAudio();
    if (hasEmergency()) return;

    question.trim();
    if (question.length() == 0) {
      Serial.println("No speech recognized");
      return;
    }

    Serial.println("Elder: " + question);
    String answer = askDeepSeek(question);
    if (hasEmergency()) return;

    answer.trim();
    if (answer.length() > 0) {
      Serial.println("AI: " + answer);
      playBaiduTTS(answer);
    }

    i2s_channel_disable(microphoneHandle);
    i2s_channel_enable(microphoneHandle);
  }

  delay(2);
}

void handleSerialTestCommand() {
  if (!Serial.available()) return;

  String command = Serial.readStringUntil('\n');
  command.trim();
  command.toUpperCase();
  if (command == "FALL") {
    Serial.println("TEST: simulated fall requested");
    setEmergency(2);
  } else if (command == "SOS") {
    Serial.println("TEST: simulated SOS requested");
    setEmergency(1);
  }
}

void sensorMonitorTask(void *parameter) {
  bool sosWasPressed = false;

  while (true) {
    bool sosPressed = digitalRead(SOS_PIN) == LOW;
    if (sosPressed && !sosWasPressed) {
      vTaskDelay(pdMS_TO_TICKS(35));
      if (digitalRead(SOS_PIN) == LOW) {
        Serial.println("ALERT: physical SOS pressed");
        setEmergency(1);
      }
    }
    sosWasPressed = sosPressed;

    float magnitude = 9.81f;
    if (mpuReady) {
      sensors_event_t accelerationEvent, gyroEvent, temperatureEvent;
      mpu.getEvent(&accelerationEvent, &gyroEvent, &temperatureEvent);
      float ax = accelerationEvent.acceleration.x;
      float ay = accelerationEvent.acceleration.y;
      float az = accelerationEvent.acceleration.z;
      magnitude = sqrtf(ax * ax + ay * ay + az * az);
    }

    portENTER_CRITICAL(&stateMux);
    currentAcceleration = magnitude;
    portEXIT_CRITICAL(&stateMux);

    uint32_t now = millis();
    if (mpuReady && now >= bootGraceUntilMs && now >= fallCooldownUntilMs) {
      switch (fallState) {
        case FALL_IDLE:
          if (magnitude < 4.0f) {
            fallState = FALL_FREE_FALL;
            fallStateStartedMs = now;
          }
          break;

        case FALL_FREE_FALL:
          if (magnitude > 25.0f && now - fallStateStartedMs <= 1000) {
            fallState = FALL_IMPACT;
            fallStateStartedMs = now;
          } else if (now - fallStateStartedMs > 1000) {
            fallState = FALL_IDLE;
          }
          break;

        case FALL_IMPACT:
          if (magnitude > 7.0f && magnitude < 12.5f &&
              now - fallStateStartedMs >= 1200) {
            Serial.println("ALERT: fall confirmed");
            setEmergency(2);
            fallCooldownUntilMs = now + 10000;
            fallState = FALL_IDLE;
          } else if (now - fallStateStartedMs > 3000) {
            fallState = FALL_IDLE;
          }
          break;
      }
    }

    long irValue = heartSensorReady ? particleSensor.getIR() : 0;
    if (heartSensorReady && irValue > 50000 && checkForBeat(irValue)) {
      long nowBeat = millis();
      if (lastBeat > 0) {
        float bpm = 60.0f / ((nowBeat - lastBeat) / 1000.0f);
        if (bpm > 20.0f && bpm < 255.0f) {
          rates[rateIndex++] = static_cast<byte>(bpm);
          rateIndex %= RATE_SIZE;
          if (validRateCount < RATE_SIZE) validRateCount++;

          int sum = 0;
          for (byte i = 0; i < validRateCount; ++i) sum += rates[i];
          int average = sum / validRateCount;

          portENTER_CRITICAL(&stateMux);
          currentHeartRate = average;
          portEXIT_CRITICAL(&stateMux);

          Serial.printf("Heart rate: %.2f BPM | average: %d\n", bpm, average);
        }
      }
      lastBeat = nowBeat;
    }

    vTaskDelay(pdMS_TO_TICKS(50));
  }
}

void setEmergency(uint8_t type) {
  portENTER_CRITICAL(&stateMux);
  if (!emergencyPending || type == 1) {
    emergencyType = type;
    emergencyPending = true;
  }
  portEXIT_CRITICAL(&stateMux);
}

bool hasEmergency() {
  portENTER_CRITICAL(&stateMux);
  bool pending = emergencyPending;
  portEXIT_CRITICAL(&stateMux);
  return pending;
}

bool clearEmergency(uint8_t expectedType) {
  bool cleared = false;
  portENTER_CRITICAL(&stateMux);
  if (emergencyPending && emergencyType == expectedType) {
    emergencyPending = false;
    emergencyType = 0;
    cleared = true;
  }
  portEXIT_CRITICAL(&stateMux);
  return cleared;
}

FallReply classifyFallReply(String reply) {
  reply.trim();
  reply.replace(" ", "");
  if (reply.length() == 0) return FALL_REPLY_UNKNOWN;

  // Check clear cancellation phrases before the generic word "摔倒".
  const char *safePhrases[] = {
      "我没事", "没事", "没有摔倒", "没摔倒", "不用帮助",
      "不需要帮助", "不用救我", "我还好", "还好", "误报"};
  for (const char *phrase : safePhrases) {
    if (reply.indexOf(phrase) >= 0) return FALL_REPLY_SAFE;
  }

  const char *helpPhrases[] = {
      "救命", "帮帮我", "帮我", "需要帮助", "快来", "摔倒了",
      "我摔倒", "起不来", "站不起来", "受伤", "很疼", "疼"};
  for (const char *phrase : helpPhrases) {
    if (reply.indexOf(phrase) >= 0) return FALL_REPLY_HELP;
  }

  return FALL_REPLY_UNKNOWN;
}

void processEmergency() {
  uint8_t type;
  portENTER_CRITICAL(&stateMux);
  type = emergencyType;
  portEXIT_CRITICAL(&stateMux);

  if (mp3 != nullptr && mp3->isRunning()) mp3->stop();
  cleanupAudioStream();

  // SOS is always sent immediately and never waits for voice confirmation.
  if (type == 1) {
    bool sent = uploadStatus("sos");
    Serial.println(sent ? "SOS uploaded" : "SOS upload failed; will retry once");
    playBaiduTTS("紧急呼救已发送，请保持冷静，我们正在联系家人。", false);
    if (!sent) uploadStatus("sos");
    clearEmergency(1);
    i2s_channel_disable(microphoneHandle);
    i2s_channel_enable(microphoneHandle);
    return;
  }

  // Remove this fall event from the pending flag while asking. A newly pressed
  // SOS can then take priority and interrupt playback/recording immediately.
  if (!clearEmergency(2)) return;

  Serial.println("FALL CHECK: asking the elder for confirmation");
  bool questionPlayed = playBaiduTTS(
      "检测到您可能摔倒了。请回答我没事，或者需要帮助。", true);

  if (hasEmergency()) {
    Serial.println("FALL CHECK: interrupted by SOS");
    return;
  }

  String reply;
  if (questionPlayed && baiduToken.length() > 0 && WiFi.status() == WL_CONNECTED) {
    delay(350);
    i2s_channel_disable(microphoneHandle);
    i2s_channel_enable(microphoneHandle);
    Serial.println("FALL CHECK: listening for 3 seconds...");
    if (recordAudio()) reply = recognizeAudio();
  }

  if (hasEmergency()) {
    Serial.println("FALL CHECK: interrupted by SOS");
    return;
  }

  reply.trim();
  Serial.println("FALL CHECK reply: " + (reply.length() ? reply : String("<no reply>")));
  FallReply decision = classifyFallReply(reply);

  if (decision == FALL_REPLY_SAFE) {
    Serial.println("FALL CHECK: elder is safe; alert cancelled");
    playBaiduTTS("好的，已取消报警。请慢慢活动，注意安全。", true);
    i2s_channel_disable(microphoneHandle);
    i2s_channel_enable(microphoneHandle);
    return;
  }

  if (decision == FALL_REPLY_HELP) {
    Serial.println("FALL CHECK: help requested; sending fall alert");
  } else {
    Serial.println("FALL CHECK: no clear reply; sending fall alert for safety");
  }

  bool sent = uploadStatus("fall");
  Serial.println(sent ? "Fall alert uploaded" : "Fall alert upload failed; will retry once");
  playBaiduTTS("跌倒警报已经发送。请不要勉强起身，保持呼吸平稳。", false);
  if (!sent) uploadStatus("fall");

  i2s_channel_disable(microphoneHandle);
  i2s_channel_enable(microphoneHandle);
}

void connectWiFi() {
  if (WiFi.status() == WL_CONNECTED) return;

  lastWiFiAttemptMs = millis();
  WiFi.persistent(false);
  WiFi.setAutoReconnect(true);
  WiFi.mode(WIFI_STA);
  WiFi.disconnect(false, false);
  delay(150);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  Serial.print("Connecting Wi-Fi");

  uint32_t started = millis();
  while (WiFi.status() != WL_CONNECTED && millis() - started < 15000) {
    delay(500);
    Serial.print('.');
  }

  if (WiFi.status() == WL_CONNECTED) {
    Serial.printf("\nWi-Fi connected\n");
    Serial.printf("  Bracelet IP : %s\n", WiFi.localIP().toString().c_str());
    Serial.printf("  Gateway     : %s\n", WiFi.gatewayIP().toString().c_str());
    Serial.printf("  Signal RSSI : %d dBm\n", WiFi.RSSI());
    Serial.printf("  Server URL  : %s\n", SERVER_URL);
  } else {
    Serial.printf("\nWi-Fi connection timed out, status=%d\n", WiFi.status());
    // Cancel the unfinished attempt before the next retry. This prevents
    // "sta is connecting, cannot set config" on the ESP32.
    WiFi.disconnect(false, false);
  }
  lastWiFiAttemptMs = millis();
}

bool uploadStatus(const char *alertType) {
  if (WiFi.status() != WL_CONNECTED) {
    Serial.println("Report skipped: Wi-Fi is not connected");
    return false;
  }

  int heartRate;
  float acceleration;
  portENTER_CRITICAL(&stateMux);
  heartRate = currentHeartRate;
  acceleration = currentAcceleration;
  portEXIT_CRITICAL(&stateMux);

  JsonDocument document;
  document["device_id"] = DEVICE_ID;
  document["heart_rate"] = heartRate;
  document["acceleration"] = roundf(acceleration * 100.0f) / 100.0f;
  document["alert_type"] = alertType;
  document["sequence"] = ++reportSequence;

  String payload;
  serializeJson(document, payload);

  WiFiClient client;
  HTTPClient http;
  http.setConnectTimeout(3000);
  http.setTimeout(4000);
  if (!http.begin(client, SERVER_URL)) {
    Serial.println("Report failed: invalid SERVER_URL");
    return false;
  }

  http.addHeader("Content-Type", "application/json");
  http.addHeader("X-Device-Token", DEVICE_TOKEN);
  int statusCode = http.POST(payload);
  String response = statusCode > 0 ? http.getString() : "";
  if (statusCode < 0) {
    Serial.printf("Report failed (%d): %s\n", statusCode,
                  http.errorToString(statusCode).c_str());
    Serial.printf("Check that the computer is on the same hotspot, SERVER_URL is correct, "
                  "api_server.py is running, and Windows allows port 5000.\n");
  } else {
    Serial.printf("Report HTTP %d: %s\n", statusCode, response.c_str());
  }
  http.end();
  return statusCode >= 200 && statusCode < 300;
}

void initMicrophone() {
  i2s_chan_config_t channelConfig =
      I2S_CHANNEL_DEFAULT_CONFIG(MIC_I2S_PORT, I2S_ROLE_MASTER);
  ESP_ERROR_CHECK(i2s_new_channel(&channelConfig, nullptr, &microphoneHandle));

  i2s_std_config_t standardConfig = {
      .clk_cfg = I2S_STD_CLK_DEFAULT_CONFIG(SAMPLE_RATE),
      .slot_cfg = I2S_STD_PHILIPS_SLOT_DEFAULT_CONFIG(
          I2S_DATA_BIT_WIDTH_32BIT, I2S_SLOT_MODE_MONO),
      .gpio_cfg = {
          .mclk = I2S_GPIO_UNUSED,
          .bclk = static_cast<gpio_num_t>(MIC_SCK),
          .ws = static_cast<gpio_num_t>(MIC_WS),
          .dout = I2S_GPIO_UNUSED,
          .din = static_cast<gpio_num_t>(MIC_SD),
          .invert_flags = {false, false, false},
      },
  };
  standardConfig.slot_cfg.slot_mask = I2S_STD_SLOT_LEFT;

  ESP_ERROR_CHECK(i2s_channel_init_std_mode(microphoneHandle, &standardConfig));
  ESP_ERROR_CHECK(i2s_channel_enable(microphoneHandle));
}

bool recordAudio() {
  size_t offset = 0;
  while (offset + 1 < AUDIO_BUFFER_SIZE) {
    if (hasEmergency()) return false;

    int32_t sample = 0;
    size_t bytesRead = 0;
    esp_err_t result = i2s_channel_read(
        microphoneHandle, &sample, sizeof(sample), &bytesRead,
        pdMS_TO_TICKS(100));

    if (result == ESP_OK && bytesRead > 0) {
      int16_t pcm = static_cast<int16_t>(sample >> 14);
      recordBuffer[offset++] = pcm & 0xFF;
      recordBuffer[offset++] = (pcm >> 8) & 0xFF;
    }
  }
  return true;
}

String recognizeAudio() {
  if (baiduToken.length() == 0 || WiFi.status() != WL_CONNECTED) return "";

  WiFiClientSecure client;
  client.setInsecure();
  HTTPClient http;
  http.setTimeout(10000);

  String url = "https://vop.baidu.com/server_api?dev_pid=1537&cuid=" +
               String(DEVICE_ID) + "&token=" + baiduToken;
  if (!http.begin(client, url)) return "";

  http.addHeader("Content-Type", "audio/pcm;rate=16000");
  int statusCode = http.POST(recordBuffer, AUDIO_BUFFER_SIZE);
  String response = statusCode > 0 ? http.getString() : "";
  http.end();

  if (statusCode != 200) {
    Serial.printf("Speech recognition HTTP %d\n", statusCode);
    return "";
  }

  JsonDocument document;
  if (deserializeJson(document, response) != DeserializationError::Ok) return "";
  if (document["err_no"].as<int>() != 0) return "";
  return document["result"][0].as<String>();
}

String askDeepSeek(const String &question) {
  if (WiFi.status() != WL_CONNECTED) return "";

  WiFiClientSecure client;
  client.setInsecure();
  HTTPClient http;
  http.setTimeout(12000);
  if (!http.begin(client, "https://api.deepseek.com/chat/completions")) return "";

  http.addHeader("Content-Type", "application/json");
  http.addHeader("Authorization", "Bearer " + DEEPSEEK_API_KEY);

  JsonDocument requestDocument;
  requestDocument["model"] = "deepseek-chat";
  requestDocument["temperature"] = 0.6;
  JsonArray messages = requestDocument["messages"].to<JsonArray>();
  JsonObject systemMessage = messages.add<JsonObject>();
  systemMessage["role"] = "system";
  systemMessage["content"] =
      "你是朝夕相护智能管家，专门陪伴长辈。回答必须温暖、口语化，且不超过20个汉字。";
  JsonObject userMessage = messages.add<JsonObject>();
  userMessage["role"] = "user";
  userMessage["content"] = question;

  String payload;
  serializeJson(requestDocument, payload);
  int statusCode = http.POST(payload);
  String response = statusCode > 0 ? http.getString() : "";
  http.end();

  if (statusCode != 200) {
    Serial.printf("DeepSeek HTTP %d: %s\n", statusCode, response.c_str());
    return "";
  }

  JsonDocument responseDocument;
  if (deserializeJson(responseDocument, response) != DeserializationError::Ok) return "";
  return responseDocument["choices"][0]["message"]["content"].as<String>();
}

bool playBaiduTTS(const String &text, bool interruptible) {
  if (baiduToken.length() == 0 || WiFi.status() != WL_CONNECTED) return false;

  if (mp3->isRunning()) mp3->stop();
  cleanupAudioStream();

  String url = "http://tsn.baidu.com/text2audio?tex=" + urlEncode(text) +
               "&lan=zh&cuid=" + String(DEVICE_ID) +
               "&ctp=1&tok=" + baiduToken + "&per=4&spd=5&aue=3";

  audioSource = new AudioFileSourceHTTPStream(url.c_str());
  streamBuffer = new AudioFileSourceBuffer(audioSource, 8192);
  if (!mp3->begin(streamBuffer, audioOutput)) {
    Serial.println("MP3 decoder failed to start");
    cleanupAudioStream();
    return false;
  }

  while (mp3->isRunning()) {
    if (interruptible && hasEmergency()) {
      mp3->stop();
      break;
    }
    if (!mp3->loop()) mp3->stop();
    delay(1);
  }

  cleanupAudioStream();
  Serial.println("TTS playback finished");
  return true;
}

void cleanupAudioStream() {
  if (streamBuffer != nullptr) {
    delete streamBuffer;
    streamBuffer = nullptr;
  }
  if (audioSource != nullptr) {
    delete audioSource;
    audioSource = nullptr;
  }
}

bool getBaiduToken() {
  if (WiFi.status() != WL_CONNECTED) return false;

  Serial.println("Requesting Baidu token...");
  WiFiClientSecure client;
  client.setInsecure();
  HTTPClient http;
  http.setTimeout(10000);

  String url =
      "https://aip.baidubce.com/oauth/2.0/token?grant_type=client_credentials"
      "&client_id=" + BAIDU_AK + "&client_secret=" + BAIDU_SK;
  if (!http.begin(client, url)) return false;

  int statusCode = http.POST("");
  String response = statusCode > 0 ? http.getString() : "";
  http.end();

  if (statusCode != 200) {
    Serial.printf("Baidu token HTTP %d\n", statusCode);
    return false;
  }

  JsonDocument document;
  if (deserializeJson(document, response) != DeserializationError::Ok) return false;
  baiduToken = document["access_token"].as<String>();
  Serial.println(baiduToken.length() > 0 ? "Baidu token ready" : "Baidu token missing");
  return baiduToken.length() > 0;
}

String urlEncode(const String &text) {
  const char hex[] = "0123456789ABCDEF";
  String encoded;
  encoded.reserve(text.length() * 3);

  for (size_t i = 0; i < text.length(); ++i) {
    uint8_t value = static_cast<uint8_t>(text[i]);
    if ((value >= 'a' && value <= 'z') ||
        (value >= 'A' && value <= 'Z') ||
        (value >= '0' && value <= '9') ||
        value == '-' || value == '_' || value == '.' || value == '~') {
      encoded += static_cast<char>(value);
    } else if (value == ' ') {
      encoded += '+';
    } else {
      encoded += '%';
      encoded += hex[value >> 4];
      encoded += hex[value & 0x0F];
    }
  }
  return encoded;
}
