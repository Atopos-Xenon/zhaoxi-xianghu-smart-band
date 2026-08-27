Page({
  selectRole(e) {
    const role = e.currentTarget.dataset.role
    wx.setStorageSync('role', role)
    const app = getApp()
    app.globalData.role = role

    if (role === 'elderly') {
      wx.switchTab({ url: '/pages/elderly-home/elderly-home' })
    } else {
      wx.switchTab({ url: '/pages/family-dashboard/family-dashboard' })
    }
  }
})
