Page({
  data: {
    medicationList: [
      { id: 1, name: '降压药', time: '08:00', taken: true },
      { id: 2, name: '降糖药', time: '14:00', taken: false }
    ],
    timeline: [
      { time: '07:30', text: '心率恢复正常 68 BPM' },
      { time: '07:15', text: '检测到起床活动' },
      { time: '06:58', text: '心率偏高 102 BPM（持续5分钟后恢复）' },
      { time: '06:30', text: '用药提醒已语音播报' }
    ]
  },

  onShow: function () {
    var app = getApp()
    if (app && app.globalData && app.globalData.medicationList.length > 0) {
      this.setData({ medicationList: app.globalData.medicationList })
    }
  },

  onAddMedication: function () {
    var that = this
    wx.showModal({
      title: '添加用药提醒',
      editable: true,
      placeholderText: '药名 时间 如: 降压药 08:00',
      confirmText: '添加',
      success: function (res) {
        if (res.confirm && res.content) {
          var parts = res.content.split(' ')
          that.setData({
            medicationList: that.data.medicationList.concat([{
              id: Date.now(),
              name: parts[0] || '药品',
              time: parts[1] || '08:00',
              taken: false
            }])
          })
        }
      }
    })
  },

  onDeleteMedication: function (e) {
    var id = e.currentTarget.dataset.id
    this.setData({
      medicationList: this.data.medicationList.filter(function (m) { return m.id !== id })
    })
  },

  onOpenWeeklyReport: function () {
    wx.showToast({ title: '周报功能即将上线', icon: 'none' })
  }
})
