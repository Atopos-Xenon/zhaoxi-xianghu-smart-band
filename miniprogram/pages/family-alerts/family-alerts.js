Page({
  data: {
    alerts: [
      { type: 'sos', triggerType: 'sos_key', time: new Date(Date.now() - 3600000).toISOString(), location: '上海市浦东新区XX小区', read: false, heartRate: 88 },
      { type: 'fall', triggerType: 'fall', time: new Date(Date.now() - 86400000).toISOString(), location: '家中客厅', read: true }
    ]
  },

  onShow() {
    var app = getApp()
    if (app && app.globalData && app.globalData.alerts && app.globalData.alerts.length > 0) {
      this.setData({ alerts: app.globalData.alerts })
    }
  },

  onAlertTap: function (e) {
    var index = e.currentTarget.dataset.index
    var alert = this.data.alerts[index]
    var key = 'alerts[' + index + '].read'
    this.setData((function () {
      var obj = {}
      obj[key] = true
      return obj
    })())
    wx.showModal({
      title: alert.type === 'sos' ? 'SOS紧急求助' : alert.type === 'fall' ? '跌倒告警' : '心率异常',
      content: '触发时间: ' + new Date(alert.time).toLocaleString() + '\n触发类型: ' + alert.triggerType + '\n位置: ' + (alert.location || '未知'),
      confirmText: '联系老人',
      cancelText: '关闭'
    })
  }
})
