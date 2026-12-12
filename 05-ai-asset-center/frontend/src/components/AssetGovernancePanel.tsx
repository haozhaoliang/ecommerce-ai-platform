import { useEffect, useState } from 'react'

type Asset = { id: string; title: string; asset_type: string; review_status: string; publish_status: string; source: string; created_at: string | null; description?: string; uri?: string; tags?: string[] }
type Delivery = { id: string; task_id: string; product_id: string; sku_id: string; version: number; document_id: string | null }
type Entry = { delivery: Delivery; assets: Asset[]; sku_code: string | null; product_code: string | null; product_name: string | null }

/** 素材审批与知识审批分开：本页只能送04待审，不自动发布可信知识。 */
export default function AssetGovernancePanel() {
  const [entries, setEntries] = useState<Entry[]>([])
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  async function request(path: string, body?: object) {
    // Stage 1：资产治理接口已要求登录与权限，raw fetch 需与 api.ts 一样携带 Bearer。
    const token = localStorage.getItem('access_token')
    const headers: Record<string, string> = {}
    if (token) headers['Authorization'] = `Bearer ${token}`
    if (body) headers['Content-Type'] = 'application/json'
    const response = await fetch(`/api/asset-governance/${path}`, body ? {
      method: 'POST', headers, body: JSON.stringify(body),
    } : { headers })
    if (!response.ok) throw new Error(`HTTP ${response.status}: ${await response.text()}`)
    return response.json()
  }
  async function load() {
    try { setEntries(await request('generated')); setError('') }
    catch (failure) { setError(String(failure)) }
  }
  useEffect(() => { void load() }, [])
  /** Stage 5：下载 03 交付的真实视频文件——签名URL换取 + 浏览器本地保存，不暴露服务器路径。 */
  async function downloadVideo(asset: Asset) {
    if (!asset.uri) return
    setBusy(true)
    try {
      const token = localStorage.getItem('access_token')
      const headers: Record<string, string> = {}
      if (token) headers['Authorization'] = `Bearer ${token}`
      const meta = await fetch(asset.uri, { headers })
      if (!meta.ok) throw new Error(`获取下载链接失败 HTTP ${meta.status}`)
      const { url, filename } = await meta.json()
      const fileResponse = await fetch(url)
      if (!fileResponse.ok) throw new Error(`下载文件失败 HTTP ${fileResponse.status}`)
      const blob = await fileResponse.blob()
      const objectUrl = URL.createObjectURL(blob)
      const anchor = document.createElement('a')
      anchor.href = objectUrl
      anchor.download = filename || `${asset.title}.mp4`
      anchor.click()
      URL.revokeObjectURL(objectUrl)
    } catch (failure) { setError(String(failure)) }
    finally { setBusy(false) }
  }
  async function act(path: string, body: object = {}) {
    setBusy(true)
    try { await request(path, body); await load() }
    catch (failure) { setError(String(failure)) }
    finally { setBusy(false) }
  }
  return <section className="p-4 border-b border-slate-700 max-h-80 overflow-auto" aria-label="运营素材治理">
    <h2>运营素材治理（服务端实际状态）</h2>
    <button disabled={busy} onClick={() => void load()}>刷新交付</button>
    {error && <p role="alert">{error}</p>}
    {!entries.length && <p>暂无运营交付记录</p>}
    {entries.map(({ delivery, assets, sku_code, product_code, product_name }) => <article key={delivery.id} className="my-3 p-3 border border-slate-700">
      <p>任务：{delivery.task_id} · 版本：{delivery.version}</p>
      <p>商品：{product_name || '未知'}（{product_code || delivery.product_id}） · SKU：{sku_code || delivery.sku_id}</p>
      {assets.map(asset => <div key={asset.id}>
        <span>{asset.title} [{asset.asset_type}] 审核：{asset.review_status} · 发布：{asset.publish_status} · 来源：{asset.source}{asset.created_at ? ` · ${asset.created_at}` : ''} </span>
        <button disabled={busy || asset.publish_status === 'published'} onClick={() => void act(`assets/${asset.id}/review`, { decision: 'approved' })}>批准</button>{' '}
        <button disabled={busy || asset.publish_status === 'published'} onClick={() => void act(`assets/${asset.id}/review`, { decision: 'rejected' })}>拒绝</button>{' '}
        <button disabled={busy || asset.review_status !== 'approved'} onClick={() => void act(`assets/${asset.id}/publish`)}>发布素材</button>{' '}
        <button disabled={busy} onClick={() => void act(`assets/${asset.id}/withdraw`)}>撤回素材</button>
        {asset.asset_type === 'video' && asset.uri && <>
          {' '}<button disabled={busy} onClick={() => void downloadVideo(asset)}>下载视频</button>
          {asset.tags?.includes('offline-mock') && <span> · ⚠️ 离线Mock分析（非真实ASR/LLM）</span>}
          {asset.description && <p className="text-xs break-all">文件信息：{asset.description}</p>}
        </>}
      </div>)}
      <button disabled={busy || !!delivery.document_id || assets.some(asset => asset.review_status !== 'approved')}
        onClick={() => void act(`generated/${delivery.id}/submit-knowledge`)}>提交04知识待审</button>
      {delivery.document_id && <p>04资料ID：{delivery.document_id}（知识状态请在04核验）</p>}
    </article>)}
  </section>
}
