'use strict'

var TTS_ENDPOINT = 'https://your-server.com/api/tts'
var USE_TTS = false

function synthesizeSpeech(text) {
  return new Promise(function (resolve, reject) {
    if (!USE_TTS) {
      reject(new Error('TTS disabled'))
      return
    }
    wx.request({
      url: TTS_ENDPOINT,
      method: 'POST',
      data: { text: text, speed: 0.8, voice: 'female' },
      timeout: 3000,
      success: function (res) {
        if (res.data && res.data.audio_url) {
          resolve(res.data.audio_url)
        } else {
          reject(new Error('TTS failed'))
        }
      },
      fail: reject
    })
  })
}

function voiceBroadcast(text) {
  return synthesizeSpeech(text).then(function (audioUrl) {
    var audio = wx.createInnerAudioContext()
    audio.src = audioUrl
    audio.play()
    return new Promise(function (resolve) {
      audio.onEnded(resolve)
      audio.onError(resolve)
    })
  })
}

module.exports = { synthesizeSpeech: synthesizeSpeech, voiceBroadcast: voiceBroadcast }
