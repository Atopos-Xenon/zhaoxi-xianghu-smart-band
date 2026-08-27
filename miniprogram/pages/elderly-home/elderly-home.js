Page({
  data: {
    healthData: { heartRate: 72, heartRateStatus: 'normal' },
    medicationList: [
      { id: 1, name: '降压药', time: '08:00', taken: true },
      { id: 2, name: '降糖药', time: '14:00', taken: false }
    ],
    sosActive: false,
    fontScale: 1
  },

  onShow: function () {
    var fs = wx.getStorageSync('fontScale')
    if (fs) {
      this.setData({ fontScale: fs })
    }
    var app = getApp()
    if (app && app.globalData) {
      this.setData({
        healthData: app.globalData.healthData || this.data.healthData,
        medicationList: (app.globalData.medicationList && app.globalData.medicationList.length) ? app.globalData.medicationList : this.data.medicationList
      })
    }
  },

  onVoiceBroadcast() {
    wx.showToast({ title: '正在播报...', icon: 'none', duration: 800 })
    var d = this.data
    var hr = d.healthData.heartRate || 0
    var status = hr > 100 ? '偏高' : hr < 50 ? '偏低' : '正常'
    var pendingMeds = d.medicationList.filter(function (m) { return !m.taken })
    var text = '您当前心率' + hr + '，' + status + '。'
    if (pendingMeds.length > 0) {
      text += '今天还有' + pendingMeds.length + '项药没有吃。'
    } else {
      text += '今天的药都已吃完。'
    }
    text += '手环已连接。'

    // 本地合成：调后端TTS; 如不可用则直接toast显示文字
    var api = require('../../utils/api.js')
    api.voiceBroadcast(text).catch(function () {
      wx.showToast({ title: text, icon: 'none', duration: 5000 })
    })
  }
})
