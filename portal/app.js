const projects = [
  { id: '01', name: 'AI 智能客服', ui: 'http://127.0.0.1:8000', health: 'http://127.0.0.1:8000/health', detail: 'RAG、业务工具、人工接管（Round6 已验收）' },
  { id: '02', name: '电商运营 Agent', ui: 'http://127.0.0.1:3002', health: 'http://127.0.0.1:8002/health', detail: 'LangGraph、人工审核与素材生成' },
  { id: '03', name: '直播切片 Agent', ui: 'http://127.0.0.1:3003', health: 'http://127.0.0.1:8003/api/health', detail: 'FFmpeg.wasm、ASR、LLM 高光分析' },
  { id: '04', name: 'AI 数据中台', ui: 'http://127.0.0.1:3004/admin', health: 'http://127.0.0.1:8004/health', detail: '清洗、脱敏、审核、知识发布' },
  { id: '05', name: 'AI 素材中心', ui: 'http://127.0.0.1:3005/materials', health: 'http://127.0.0.1:8004/health', detail: '图片、视频、文本与 SKU 关联' },
  { id: '06', name: 'AI 销售考核', ui: 'http://127.0.0.1:3006/quiz', health: 'http://127.0.0.1:8004/health', detail: '出题、作答、AI 评分与人工复核' },
  { id: '07', name: 'MCP 与 Agent 平台', ui: 'http://127.0.0.1:3007', health: 'http://127.0.0.1:8007/api/health', detail: '模型路由、工具、配额与 Trace' },
  { id: '08', name: '模型训练与微调', ui: 'http://127.0.0.1:3008', health: null, detail: '数据集、SFT、LoRA、QLoRA 与评估' },
]

const container = document.querySelector('#services')
const refreshButton = document.querySelector('#refresh')
const budgetList = document.querySelector('#budget-list')
const budgetModes = {
  'real-historical': '真实历史台账', 'offline-demo': '离线演示', 'mock-demo': 'Mock 演示',
  'no-model-calls': '无模型调用', 'offline-template': '离线模板', 'not-aggregated': '未汇聚（需项目密钥）',
  'no-runtime': '无运行服务',
  // Stage 11：02 逐次调用台账的 mode 标签（如实区分离线替身与真实调用）。
  'offline': '离线调用台账', 'real': '真实调用台账', 'offline+real': '离线+真实台账',
  'not-yet-recorded': '尚无调用记录', 'empty': '台账为空',
  'depends-profile': '取决于启动配置',
}
const ssoForm = document.querySelector('#sso-form')
const ssoMessage = document.querySelector('#sso-message')
const ssoCodeKey = 'ecommerce_sso_code'

function currentSsoToken() {
  return localStorage.getItem(ssoCodeKey)
}

function withSso(url) {
  const token = currentSsoToken()
  if (!token) return url
  const target = new URL(url)
  target.searchParams.set('sso_code', token)
  return target.toString()
}

function renderCard(project, status = 'checking') {
  const existing = document.querySelector(`[data-project="${project.id}"]`)
  const card = existing || document.createElement('article')
  card.dataset.project = project.id
  card.className = 'card'
  const label = ({ available: 'HTTP可用', stopped: '未启动', unconfigured: '未配置运行服务', error: '异常', checking: '检查中' })[status] || '未知'
  card.innerHTML = `
    <div class="card-head"><span class="number">${project.id}</span><span class="status ${status}">${label}</span></div>
    <h2>${project.name}</h2><p>${project.detail}</p>
    <a href="${withSso(project.ui)}" target="_blank" rel="noreferrer">打开独立前端 →</a>`
  if (!existing) container.appendChild(card)
}

async function refreshBudget() {
  try {
    const response = await fetch('/api/budget', { cache: 'no-store', signal: AbortSignal.timeout(10000) })
    if (!response.ok) throw new Error('预算代理不可用')
    const data = await response.json()
    document.querySelector('#budget-note').textContent = data.note || ''
    budgetList.innerHTML = ''
    data.projects.forEach(item => {
      const project = projects.find(entry => entry.id === item.id)
      const row = document.createElement('article')
      row.className = 'budget-row'
      const ledgers = (item.ledgers || []).map(ledger => {
        if (ledger.error) return `<small>${ledger.runtime_dir}：${ledger.error}</small>`
        // Stage 11：02 台账按 mode 分组（offline/real），无预算上限字段，如实展示请求数与实际 Token。
        if (ledger.by_mode) {
          const parts = Object.entries(ledger.by_mode).map(([mode, stats]) =>
            `${mode} 请求 ${stats.requests ?? 0}，实际 Token ${stats.actual_tokens ?? 0}`).join('；')
          return `<small>${ledger.runtime_dir}：${parts || '暂无有效调用记录'}</small>`
        }
        return `<small>${ledger.runtime_dir}：请求 ${ledger.requests ?? '-'} / 上限 ${ledger.max_requests ?? '-'}；实际 Token ${ledger.actual_tokens ?? '-'}，预留 ${ledger.reserved_tokens ?? '-'} / 上限 ${ledger.max_estimated_tokens ?? '-'}</small>`
      }).join('')
      row.innerHTML = `
        <div class="budget-head"><span class="number">${item.id}</span><strong>${project?.name || item.id}</strong><span class="budget-mode">${budgetModes[item.mode] || item.mode}</span></div>
        ${ledgers}<p>${item.note}</p>`
      budgetList.appendChild(row)
    })
  } catch {
    document.querySelector('#budget-note').textContent = '预算台账暂不可用（门户代理异常）。'
    budgetList.innerHTML = ''
  }
}

async function refreshReadiness() {
  const note = document.querySelector('#readiness-note')
  const list = document.querySelector('#readiness-list')
  list.replaceChildren()
  try {
    const response = await fetch('/api/readiness', { cache: 'no-store', signal: AbortSignal.timeout(5000) })
    if (!response.ok) throw new Error()
    const { generated_at, checks } = await response.json()
    if (!generated_at) {
      note.textContent = '暂无业务就绪报告。运行 bash scripts/local_real_platform.sh readiness 生成报告。'
      return
    }
    note.textContent = '最近业务检查 ' + new Date(generated_at).toLocaleString('zh-CN')
    const labels = { ready: '通过', blocked: '阻塞', warning: '有缺项', unchecked: '待验证', manual: '独立运行' }
    for (const check of checks) {
      const item = document.createElement('li')
      item.textContent = `${check.project} ${check.name} · ${labels[check.state] || '未知'} · ${check.detail}`
      list.appendChild(item)
    }
  } catch {
    note.textContent = '业务就绪报告暂不可读取。'
  }
}

async function refresh() {
  refreshButton.disabled = true
  projects.forEach(project => renderCard(project))
  try {
    const response = await fetch('/api/status', { signal: AbortSignal.timeout(10000), cache: 'no-store' })
    if (!response.ok) throw new Error('健康代理不可用')
    const states = await response.json()
    projects.forEach(project => {
      const state = states.find(item => item.id === project.id)
      renderCard(project, state?.status || 'error')
      const card = document.querySelector(`[data-project="${project.id}"]`)
      const detail = document.createElement('small')
      detail.textContent = `前端：${state?.frontend || '未知'}；后端：${state?.backend || '未知'}。仅HTTP存活检查。`
      card.appendChild(detail)
    })
    document.querySelector('#online-count').textContent = String(states.filter(item => item.status === 'available').length)
  } catch {
    projects.forEach(project => renderCard(project, 'error'))
    document.querySelector('#online-count').textContent = '0'
  }
  document.querySelector('#checked-at').textContent = new Date().toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' })
  refreshButton.disabled = false
  refreshBudget()
  refreshReadiness()
}

refreshButton.addEventListener('click', refresh)
ssoForm?.addEventListener('submit', async event => {
  event.preventDefault()
  const username = document.querySelector('#sso-username').value
  const password = document.querySelector('#sso-password').value
  try {
    // Stage 1 修复：登录必须走门户同源 SSO 代理（返回一次性短码 code），
    // 原先直连共享后端 /api/auth/login 的响应里没有 code 字段，导致跳转永远不带 sso_code。
    const response = await fetch('/api/sso/login', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ username, password })
    })
    const data = await response.json()
    if (!response.ok) throw new Error(data?.detail?.message || data?.detail || '登录失败')
    // 只保存一次性短码，不把长期JWT放进URL或门户页面脚本。
    localStorage.setItem(ssoCodeKey, data.code)
    ssoMessage.textContent = `已登录：${data.user?.username || username}`
    refresh()
  } catch (error) {
    ssoMessage.textContent = error.message || '登录失败'
  }
})

document.querySelector('#sso-register')?.addEventListener('click', async () => {
  const username = document.querySelector('#sso-username').value
  const password = document.querySelector('#sso-password').value
  try {
    const response = await fetch('http://127.0.0.1:8004/api/auth/register', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ username, password })
    })
    const data = await response.json()
    ssoMessage.textContent = response.ok ? '注册成功，请点击登录' : (data?.detail?.message || '注册失败')
  } catch { ssoMessage.textContent = '共享后端不可用' }
})
refresh()
