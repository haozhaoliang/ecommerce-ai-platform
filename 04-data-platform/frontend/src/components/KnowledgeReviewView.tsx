import { useCallback, useEffect, useState } from 'react'
import api from '../api'
import { useAuth } from '../contexts/AuthContext'

/** 暂存资料行：与共享后端 GET /api/commerce-flow/documents 响应逐字段对应。 */
type Document = {
  id: string
  title: string
  status: 'pending' | 'approved' | 'rejected' | 'published' | 'withdrawn'
  version: number
  source_type: string
  source_ref: string
  sku_code: string | null
  product_code: string | null
  product_name: string | null
  cleaned_content: string
  requires_knowledge_body: boolean
  reviewed_by: string | null
  reviewed_at: string | null
  published_knowledge_id: number | null
  created_at: string | null
}

const STATUS_LABELS: Record<Document['status'], string> = {
  pending: '待审核', approved: '已通过', rejected: '已拒绝', published: '已发布', withdrawn: '已撤回',
}

/**
 * 04商品知识审核工作台（Stage 3）。
 *
 * 业务职责：展示05素材中心提交的知识暂存资料（knowledge_documents），
 * 由人工执行通过/拒绝/发布/撤回；全部复用共享后端既有 commerce-flow
 * 审核与发布门禁，本组件不新建平行审核状态机。
 * 调用链：本视图 → GET /api/commerce-flow/documents（列表）
 *        → POST /documents/{id}/review|publish|withdraw（既有接口）。
 * 状态边界：仅 approved 可发布；published 须先撤回才能改判；
 * 拒绝/待审核内容不会进入01可信知识快照（后端 published+verified 过滤）。
 * 审核人取当前登录用户名，审核时间由服务端留痕；来源 source_ref 保留
 * 交付追溯链（delivery:{id}:task:{task}:v{version}）。
 */
export default function KnowledgeReviewView() {
  const { user } = useAuth()
  const [documents, setDocuments] = useState<Document[]>([])
  const [statusFilter, setStatusFilter] = useState('all')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [drafts, setDrafts] = useState<Record<string, string>>({})

  const load = useCallback(async () => {
    try {
      const params = statusFilter === 'all' ? {} : { status: statusFilter }
      const response = await api.get('/commerce-flow/documents', { params })
      setDocuments(response.data.documents)
      setError('')
    } catch (failure: any) {
      setError(failure?.response?.data?.detail?.message || String(failure))
    }
  }, [statusFilter])

  useEffect(() => { void load() }, [load])

  async function act(path: string, body?: object) {
    setBusy(true)
    try {
      await api.post(path, body)
      await load()
      return true
    } catch (failure: any) {
      const detail = failure?.response?.data?.detail
      setError(typeof detail === 'string' ? detail : detail?.message || String(failure))
      return false
    } finally {
      setBusy(false)
    }
  }

  async function review(doc: Document, decision: 'approved' | 'rejected') {
    // 审核人必须是真实登录身份，不允许匿名或硬编码审核人。
    if (!user?.username) return
    const draft = drafts[doc.id]?.trim()
    const body = { decision, reviewer: user.username }
    const saved = await act(`/commerce-flow/documents/${doc.id}/review`,
      decision === 'approved' && draft ? { ...body, cleaned_content: draft } : body)
    if (saved) {
      setDrafts(current => {
        const next = { ...current }
        delete next[doc.id]
        return next
      })
    }
  }

  return (
    <section className="flex-1 h-full overflow-auto p-6 text-gray-200" aria-label="商品知识审核">
      <header className="mb-4">
        <h1 className="text-xl font-bold text-white">商品知识审核</h1>
        <p className="text-sm text-gray-400 mt-1">
          05素材提交 → 人工审核 → 发布进入01可信知识快照；待审核与拒绝内容不会发布。来源与审核留痕可追溯。
        </p>
      </header>
      <div className="flex items-center gap-3 mb-4">
        <label className="text-sm text-gray-400" htmlFor="status-filter">状态筛选</label>
        <select id="status-filter" value={statusFilter} onChange={event => setStatusFilter(event.target.value)}
          className="bg-dark-800 border border-dark-600 rounded-lg px-3 py-1.5 text-sm">
          <option value="all">全部</option>
          <option value="pending">待审核</option>
          <option value="approved">已通过</option>
          <option value="rejected">已拒绝</option>
          <option value="published">已发布</option>
          <option value="withdrawn">已撤回</option>
        </select>
        <button disabled={busy} onClick={() => void load()}
          className="px-3 py-1.5 rounded-lg bg-dark-700 hover:bg-dark-600 text-sm disabled:opacity-50">刷新</button>
      </div>
      {error && <p role="alert" className="mb-3 text-sm text-red-400">{error}</p>}
      {!documents.length && <p className="text-sm text-gray-500">暂无暂存资料</p>}
      <div className="flex flex-col gap-4">
        {documents.map(doc => (
          <article key={doc.id} className="p-4 rounded-xl border border-dark-600 bg-dark-800/60">
            <div className="flex items-center justify-between gap-3 flex-wrap">
              <h2 className="font-semibold text-white">{doc.title}</h2>
              <span className="text-xs px-2 py-1 rounded-full bg-dark-700 text-accent-primary">{STATUS_LABELS[doc.status]} · v{doc.version}</span>
            </div>
            <p className="text-xs text-gray-400 mt-2">
              商品：{doc.product_name || '未知'}（{doc.product_code || '无编码'}） · SKU：{doc.sku_code || '未关联'}
            </p>
            <p className="text-xs text-gray-400 mt-1 break-all">
              来源：{doc.source_type} · {doc.source_ref || '无引用'} · 提交：{doc.created_at || '未知'}
            </p>
            <p className="text-xs text-gray-400 mt-1">
              审核人：{doc.reviewed_by || '—'} · 审核时间：{doc.reviewed_at || '—'}
              {doc.published_knowledge_id != null && <> · 已发布知识ID：{doc.published_knowledge_id}</>}
            </p>
            <p className="text-sm text-gray-300 mt-3 whitespace-pre-wrap max-h-40 overflow-auto">{doc.cleaned_content}</p>
            {doc.status !== 'published' && (
              <label className="mt-3 block text-sm text-gray-300">
                {doc.requires_knowledge_body ? '填写经核对的商品知识正文（必填）' : '修订知识正文'}
                <textarea rows={3} maxLength={20000} disabled={busy}
                  value={drafts[doc.id] ?? ''}
                  onChange={event => setDrafts({ ...drafts, [doc.id]: event.target.value })}
                  placeholder={doc.requires_knowledge_body ? '根据视频核对商品事实，写出客服可以引用的正文' : '留空时保留已有正文'}
                  className="mt-1 block w-full rounded-lg border border-dark-600 bg-dark-800 p-2"
                />
              </label>
            )}
            <div className="flex gap-2 mt-3 flex-wrap">
              <button disabled={busy || doc.status === 'published' || (doc.requires_knowledge_body && (drafts[doc.id]?.trim().length ?? 0) < 10)} onClick={() => void review(doc, 'approved')}
                className="px-3 py-1.5 rounded-lg bg-emerald-600/80 hover:bg-emerald-600 text-sm text-white disabled:opacity-40">通过</button>
              <button disabled={busy || doc.status === 'published'} onClick={() => void review(doc, 'rejected')}
                className="px-3 py-1.5 rounded-lg bg-red-600/70 hover:bg-red-600 text-sm text-white disabled:opacity-40">拒绝</button>
              <button disabled={busy || doc.status !== 'approved' || doc.requires_knowledge_body} onClick={() => void act(`/commerce-flow/documents/${doc.id}/publish`)}
                className="px-3 py-1.5 rounded-lg bg-accent-primary/80 hover:bg-accent-primary text-sm text-white disabled:opacity-40">发布</button>
              <button disabled={busy || doc.status !== 'published'} onClick={() => void act(`/commerce-flow/documents/${doc.id}/withdraw`)}
                className="px-3 py-1.5 rounded-lg bg-dark-600 hover:bg-dark-500 text-sm disabled:opacity-40">撤回</button>
            </div>
          </article>
        ))}
      </div>
    </section>
  )
}
