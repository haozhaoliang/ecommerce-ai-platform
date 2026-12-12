import { createApp } from 'vue'
import App from './App.vue'
import './style.css'

async function consumePortalSso() {
  const code = new URLSearchParams(window.location.search).get('sso_code')
  if (!code) return
  const response = await fetch(`http://127.0.0.1:3000/api/sso/consume?code=${encodeURIComponent(code)}`)
  if (response.ok) localStorage.setItem('token', (await response.json()).access_token)
  window.history.replaceState({}, document.title, window.location.pathname)
}

consumePortalSso().finally(() => createApp(App).mount('#app'))
