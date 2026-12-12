// Polyfill: crypto.randomUUID 在 HTTP（非 HTTPS）环境下不可用
if (typeof crypto !== 'undefined' && !crypto.randomUUID) {
  crypto.randomUUID = () => {
    return '10000000-1000-4000-8000-100000000000'.replace(/[018]/g, (c: string) =>
      (+c ^ crypto.getRandomValues(new Uint8Array(1))[0] & 15 >> +c / 4).toString(16)
    ) as `${string}-${string}-${string}-${string}-${string}`;
  };
}

import React from 'react'
import ReactDOM from 'react-dom/client'
import App from './App'
import './index.css'

// Stage 1：与 05/06 相同的门户 SSO 消费逻辑——URL 携带 sso_code 时向门户换取访问Token。
async function consumePortalSso() {
  const code = new URLSearchParams(window.location.search).get('sso_code')
  if (!code) return
  const response = await fetch(`http://127.0.0.1:3000/api/sso/consume?code=${encodeURIComponent(code)}`)
  if (response.ok) localStorage.setItem('access_token', (await response.json()).access_token)
  window.history.replaceState({}, document.title, window.location.pathname)
}

consumePortalSso().finally(() => ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode><App /></React.StrictMode>,
))
