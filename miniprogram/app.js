'use strict'

// 设为 true 使用模拟数据（调试/演示）; false 连接真实MQTT
const MOCK_MODE = true

const MOCK_DATA = {
  deviceStatus: { online: true, battery: 85, lastSeen: '刚刚' },
  healthData: { heartRate: 72, heartRateStatus: 'normal' },
  medicationList: [
    { id: 1, name: '降压药', time: '08:00', taken: true },
    { id: 2, name: '降糖药', time: '14:00', taken: false }
  ],
  alerts: [
    { type: 'sos', triggerType: 'sos_key', time: new Date(Date.now() - 3600000).toISOString(), location: '上海市浦东新区XX小区', read: false, heartRate: 88 },
    { type: 'fall', triggerType: 'fall', time: new Date(Date.now() - 86400000).toISOString(), location: '家中客厅', read: true }
  ]
}

App({
  globalData: {
    role: null,
    mock: MOCK_MODE,
    deviceStatus: MOCK_MODE ? { ...MOCK_DATA.deviceStatus } : { online: false, battery: 0, lastSeen: '' },
    healthData: MOCK_MODE ? { ...MOCK_DATA.healthData } : { heartRate: 0, heartRateStatus: 'normal' },
    medicationList: MOCK_MODE ? [...MOCK_DATA.medicationList] : [],
    alerts: MOCK_MODE ? [...MOCK_DATA.alerts] : []
  },

  onLaunch() {
    const role = wx.getStorageSync('role')
    if (role) {
      this.globalData.role = role
      if (!MOCK_MODE) {
        const MQTT = require('./utils/mqtt.js')
        this.globalData.mqtt = MQTT.connect({
          url: 'wss://your-mqtt-broker.com/mqtt',
          clientId: 'miniprogram_' + Date.now(),
          onMessage: (topic, payload) => this.handleMQTTMessage(topic, payload)
        })
      } else {
        this.startMockData()
      }
    }
  },

  startMockData() {
    // 模拟心率波动
    setInterval(() => {
      const hr = 68 + Math.round(Math.random() * 12)
      this.globalData.healthData.heartRate = hr
      this.globalData.healthData.heartRateStatus =
        hr > 100 ? 'high' : hr < 50 ? 'low' : 'normal'
    }, 5000)

  },

  handleMQTTMessage(topic, payload) {
    try {
      const data = JSON.parse(payload)
      switch (topic) {
        case 'device/status':
          this.globalData.deviceStatus = { ...this.globalData.deviceStatus, ...data }
          break
        case 'device/heartrate':
          this.globalData.healthData.heartRate = data.value
          this.globalData.healthData.heartRateStatus =
            data.value > 100 ? 'high' : data.value < 50 ? 'low' : 'normal'
          break
        case 'device/alert':
          this.globalData.alerts.unshift({ ...data, time: new Date().toISOString(), read: false })
          if (data.type === 'sos') this.triggerSOSAlert(data)
          break
        case 'device/medication':
          this.globalData.medicationList = data.list || []
          break
      }
    } catch (e) {
      console.error('MQTT parse error:', e)
    }
  },

  triggerSOSAlert(data) {
    wx.vibrateLong()
    const alertText = data.triggerType === 'sos_key'
      ? '老人按下了SOS紧急按钮！'
      : data.triggerType === 'fall'
        ? '检测到老人可能跌倒！'
        : '老人心率异常！'
    wx.showModal({
      title: '⚠️ 紧急告警',
      content: alertText,
      confirmText: '查看详情',
      cancelText: '知道了',
      success: (res) => {
        if (res.confirm) wx.navigateTo({ url: '/pages/family-alerts/family-alerts' })
      }
    })
  }
})
