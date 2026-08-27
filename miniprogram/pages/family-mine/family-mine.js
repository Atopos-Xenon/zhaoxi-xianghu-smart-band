Page({
  data: {
    deviceStatus: { online: true, battery: 85 },
    elderInfo: {
      name: '张建国',
      age: '72',
      medical: '高血压、糖尿病',
      contact: '139****6789'
    }
  },

  onShow: function () {
    var app = getApp()
    if (app && app.globalData && app.globalData.deviceStatus) {
      this.setData({ deviceStatus: app.globalData.deviceStatus })
    }
  },

  onScanQRCode: function () {
    wx.scanCode({
      success: function () {
        wx.showToast({ title: '绑定成功', icon: 'success' })
      },
      fail: function () {
        wx.showToast({ title: '扫码失败，请重试', icon: 'none' })
      }
    })
  },

  onEditField: function (e) {
    var field = e.currentTarget.dataset.field
    var labels = { name: '姓名', age: '年龄', medical: '健康备注', contact: '紧急联系电话' }
    var that = this
    wx.showModal({
      title: '编辑' + labels[field],
      editable: true,
      placeholderText: this.data.elderInfo[field] || '',
      confirmText: '保存',
      success: function (res) {
        if (res.confirm && res.content) {
          var key = 'elderInfo.' + field
          var obj = {}
          obj[key] = res.content
          that.setData(obj)
        }
      }
    })
  },

  onShowDisclaimer: function () {
    wx.showModal({
      title: '免责声明',
      content: '朝夕相护手环并非医疗器械，心率数据仅供参考，不可用于医疗诊断。本产品为大学生创新竞赛原型，各项功能正在持续完善中。',
      showCancel: false,
      confirmText: '我知道了'
    })
  }
})
