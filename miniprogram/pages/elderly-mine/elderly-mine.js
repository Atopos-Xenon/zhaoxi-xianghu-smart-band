Page({
  data: {
    deviceStatus: { online: true, battery: 85, lastSeen: '刚刚' },
    fontScale: 1
  },

  onShow() {
    var app = getApp()
    if (app && app.globalData && app.globalData.deviceStatus) {
      this.setData({ deviceStatus: app.globalData.deviceStatus })
    }
    var fs = wx.getStorageSync('fontScale')
    if (fs) {
      this.setData({ fontScale: fs })
    }
  },

  setFontSize: function (e) {
    var val = Number(e.currentTarget.dataset.size)
    console.log('setFontSize called, val=', val)
    this.setData({ fontScale: val })
    wx.setStorageSync('fontScale', val)
    wx.showToast({ title: '已设为' + (val === 0.8 ? '小' : val === 1 ? '中' : '大') + '字体', icon: 'success', duration: 800 })
  }
})
