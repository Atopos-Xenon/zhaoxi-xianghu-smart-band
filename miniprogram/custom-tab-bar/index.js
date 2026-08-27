Component({
  data: {
    role: '',
    selected: 0
  },
  lifetimes: {
    attached() {
      const app = getApp()
      this.setData({ role: app.globalData.role || 'family' })
    }
  },
  methods: {
    switchTab(e) {
      const { index, path } = e.currentTarget.dataset
      this.setData({ selected: index })
      wx.switchTab({ url: path })
    }
  }
})
