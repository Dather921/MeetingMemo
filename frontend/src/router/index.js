import { createRouter, createWebHistory } from 'vue-router'
import Home from '../views/Home.vue'
import LiveMonitor from '../views/LiveMonitor.vue'
import MeetingList from '../views/MeetingList.vue'
import MeetingPlayback from '../views/MeetingPlayback.vue'

const routes = [
  {
    path: '/',
    name: 'home',
    component: Home
  },
  {
    path: '/live-monitor',
    name: 'live-monitor',
    component: LiveMonitor
  },
  {
    path: '/meetings',
    name: 'meetings',
    component: MeetingList
  },
  {
    path: '/meeting/:id',
    name: 'meeting-playback',
    component: MeetingPlayback,
    props: true
  }
]

const router = createRouter({
  history: createWebHistory(),
  routes
})

export default router
