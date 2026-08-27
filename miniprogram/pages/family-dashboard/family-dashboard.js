Page({
  data: {
    deviceStatus: { online: true, battery: 85, lastSeen: '刚刚' },
    healthData: { heartRate: 72, heartRateStatus: 'normal' },
    medicationList: [
      { id: 1, name: '降压药', time: '08:00', taken: true },
      { id: 2, name: '降糖药', time: '14:00', taken: false }
    ]
  },

  onShow() {
    var app = getApp()
    if (app && app.globalData) {
      this.setData({
        deviceStatus: app.globalData.deviceStatus || this.data.deviceStatus,
        healthData: app.globalData.healthData || this.data.healthData,
        medicationList: app.globalData.medicationList.length > 0
          ? app.globalData.medicationList
          : this.data.medicationList
      })
    }
  }
})
