/** 复核前只读展示已保存的试卷内容和来源，不推断缺失字段。 */
import { ChevronLeft } from 'lucide-react'
import type { QuizData } from '../api'

const missing = '未保存'

function savedText(value: unknown): string {
  if (typeof value === 'string') return value.trim()
  if (typeof value === 'number') return String(value)
  return ''
}

function savedItems(value: unknown): string[] {
  if (Array.isArray(value)) {
    return value.flatMap(item => {
      if (item && typeof item === 'object' && !Array.isArray(item)) {
        const entry = item as Record<string, unknown>
        const text = savedText(entry.text) || savedText(entry.content) || savedText(entry.value)
        const label = savedText(entry.label)
        if (text) return [label ? `${label}：${text}` : text]
      }
      return savedItems(item)
    })
  }
  if (value && typeof value === 'object') {
    return Object.entries(value).flatMap(([label, item]) =>
      savedItems(item).map(text => `${label}：${text}`))
  }
  const text = savedText(value)
  return text ? [text] : []
}

interface QuizPreviewProps {
  quiz: QuizData
  reviewLabel: string
  onBack: () => void
}

export default function QuizPreview({ quiz, reviewLabel, onBack }: QuizPreviewProps) {
  return (
    <section className="flex-1 min-h-0 flex flex-col overflow-hidden bg-dark-900" aria-label="试卷预览">
      <header className="flex items-center gap-3 px-6 py-4 border-b border-dark-600">
        <button onClick={onBack} className="flex items-center gap-1 p-2 text-gray-300 hover:bg-dark-700 rounded-lg">
          <ChevronLeft size={18} /> 返回试卷列表
        </button>
        <div>
          <h2 className="text-lg font-bold text-white">试卷预览：{quiz.title}</h2>
          <p className="text-sm text-gray-400">
            {reviewLabel} · {quiz.question_count} 题 · 商品：{quiz.product_code || missing}
          </p>
        </div>
      </header>
      <div className="flex-1 min-h-0 overflow-y-auto p-6 space-y-4">
        {quiz.questions.map((question, index) => {
          const options = savedItems(question.options ?? question.choices)
          const rubric = savedItems(question.scoring_points ?? question.grading_points ?? question.rubric)
          return (
            <article key={question.id} className="rounded-xl bg-dark-800 border border-dark-600 p-5 space-y-3">
              <h3 className="font-medium text-white whitespace-pre-wrap">
                第 {index + 1} 题 · {savedText(question.question) || '未保存题干'}
              </h3>
              {options.length > 0 ? (
                <ul aria-label="选项" className="list-disc pl-5 text-sm text-gray-300">
                  {options.map((option, index) => <li key={index}>{option}</li>)}
                </ul>
              ) : <p className="text-sm text-gray-400">未保存选项</p>}
              <p className="text-sm text-gray-300 whitespace-pre-wrap">参考答案：{savedText(question.reference_answer) || missing}</p>
              <p className="text-sm text-gray-300 whitespace-pre-wrap">评分要点：{rubric.join('\n') || missing}</p>
              <p className="text-xs text-gray-400">逐题来源知识 ID：{question.source_knowledge_id ?? missing}</p>
            </article>
          )
        })}
        <section className="rounded-xl bg-dark-800 border border-dark-600 p-5" aria-label="试卷知识来源">
          <h3 className="font-medium text-white mb-3">试卷知识来源（出题时保存）</h3>
          {quiz.source_refs?.length ? (
            <ul className="space-y-3 text-sm text-gray-300">
              {quiz.source_refs.map((source, index) => (
                <li key={index} className="break-words">
                  <p>{savedText(source.title) || '未保存来源标题'}</p>
                  <p className="text-gray-400">知识 ID：{source.knowledge_id ?? missing} · 版本：{source.version ?? missing} · 分类：{source.scene_category || missing}</p>
                  <p className="text-gray-400">商品 ID：{source.product_id || missing} · SKU ID：{source.sku_id || missing}</p>
                  <p className="text-gray-400">来源标识：{savedText(source.source_ref) || missing}</p>
                </li>
              ))}
            </ul>
          ) : <p className="text-sm text-gray-400">此试卷未保存知识来源</p>}
        </section>
      </div>
    </section>
  )
}
