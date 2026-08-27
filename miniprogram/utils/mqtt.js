'use strict'

let mqttTask = null

/**
 * Connect to MQTT broker via WebSocket
 */
function connect({ url, clientId, onMessage }) {
  const task = wx.connectSocket({
    url: url,
    protocols: ['mqtt']
  })

  task.onOpen(() => {
    console.log('[MQTT] connected')
    subscribe(task, 'device/status')
    subscribe(task, 'device/heartrate')
    subscribe(task, 'device/alert')
    subscribe(task, 'device/medication')
  })

  task.onMessage((res) => {
    onMessage(res.topic, res.data)
  })

  task.onClose(() => {
    console.log('[MQTT] disconnected, reconnect in 5s')
    setTimeout(() => connect({ url, clientId, onMessage }), 5000)
  })

  task.onError((err) => {
    console.error('[MQTT] error:', err)
  })

  mqttTask = task
  return task
}

function subscribe(task, topic) {
  task.send({
    data: JSON.stringify({ type: 'subscribe', topic: topic })
  })
}

function disconnect() {
  if (mqttTask) {
    mqttTask.close()
    mqttTask = null
  }
}

module.exports = { connect, disconnect }
