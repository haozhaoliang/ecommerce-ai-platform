/**
 * Stage 5：03 直播切片 → 05 素材中心交付弹窗。
 *
 * 业务职责：将原视频在浏览器内切片，或在单切片任务中复用已导出的 MP4，
 * 再按关联 SKU 经 03 后端代理交付到 05。
 * 调用链：本组件 → services/api.deliverClip → 03后端 /api/delivery/clips
 * → 共享后端 /api/asset-governance/clips（幂等收据 + 素材登记单事务）。
 * 状态变化：交付结果区分 已交付/幂等命中/内容冲突/失败；素材初始为待审核，
 * 不会自动发布为可信知识。异常边界：交付进行中禁止关闭；切片可取消；
 * 上游错误（409冲突/404无效SKU/503未配置凭据）逐段如实展示，不静默吞掉。
 */
import { useMemo, useRef, useState } from 'react';

import {
  deliverClip,
  searchDeliverySkus,
  type ClipDeliveryResult,
  type DeliverySkuItem,
} from '../services/api';
import { formatFileSize } from '../services/audioExtractor';
import {
  exportVideoClipsLocally,
  type LocalClipExportProgress,
  type LocalClipFile,
} from '../services/videoClipExporter';
import type { TaskDetail } from '../types/task';
import { evaluateVideoSelection } from '../utils/videoFileMatch';

interface ClipDeliveryModalProps {
  task: TaskDetail;
  onClose: () => void;
}

interface DeliveryRow {
  clipIndex: number;
  title: string;
  status: 'delivered' | 'idempotent' | 'conflict' | 'failed';
  detail: string;
  deliveryId?: string;
  sha256?: string;
}

const STATUS_LABEL: Record<DeliveryRow['status'], string> = {
  delivered: '✅ 已交付',
  idempotent: '♻️ 幂等命中（此前已交付）',
  conflict: '⚠️ 内容冲突（同切片不同文件）',
  failed: '❌ 失败',
};

function errorDetail(error: unknown): string {
  if (typeof error === 'object' && error !== null && 'response' in error) {
    const resp = (error as { response?: { data?: { detail?: unknown } } }).response;
    const detail = resp?.data?.detail;
    if (typeof detail === 'string') return detail;
    if (detail != null) return JSON.stringify(detail);
  }
  return error instanceof Error ? error.message : String(error);
}

function errorStatus(error: unknown): number | null {
  if (typeof error === 'object' && error !== null && 'response' in error) {
    return (error as { response?: { status?: number } }).response?.status ?? null;
  }
  return null;
}

export default function ClipDeliveryModal({ task, onClose }: ClipDeliveryModalProps) {
  const [skuQuery, setSkuQuery] = useState('');
  const [skuResults, setSkuResults] = useState<DeliverySkuItem[]>([]);
  const [selectedSku, setSelectedSku] = useState<DeliverySkuItem | null>(null);
  const [searching, setSearching] = useState(false);
  const [searchError, setSearchError] = useState('');

  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [exportedFile, setExportedFile] = useState<File | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const singleClip = task.clips?.length === 1 ? task.clips[0] : null;

  const [busy, setBusy] = useState(false);
  const [phase, setPhase] = useState<'idle' | 'exporting' | 'delivering' | 'done'>('idle');
  const [progress, setProgress] = useState<LocalClipExportProgress | null>(null);
  const [rows, setRows] = useState<DeliveryRow[]>([]);
  const [fatalError, setFatalError] = useState('');
  const abortRef = useRef<AbortController | null>(null);

  const selectionResult = useMemo(() => {
    if (!selectedFile) return null;
    return evaluateVideoSelection({
      taskFilename: task.video_filename,
      fileName: selectedFile.name,
      mimeType: selectedFile.type,
      sizeBytes: selectedFile.size,
    });
  }, [selectedFile, task.video_filename]);

  const handleSearch = async () => {
    if (!skuQuery.trim() || searching) return;
    setSearching(true);
    setSearchError('');
    try {
      const items = await searchDeliverySkus(skuQuery.trim());
      setSkuResults(items);
      if (items.length === 0) setSearchError('未找到匹配商品，请更换关键词');
    } catch (error) {
      setSearchError(`商品搜索失败：${errorDetail(error)}`);
    } finally {
      setSearching(false);
    }
  };

  const handleDeliver = async () => {
    if (!selectedSku || busy || !task.clips?.length) return;
    const existingClip = singleClip && exportedFile
      ? { clipIndex: singleClip.clip_index, title: singleClip.title, outputName: exportedFile.name, blob: exportedFile }
      : null;
    if (!existingClip && (!selectedFile || !selectionResult?.isVideoLike)) return;
    setBusy(true);
    setFatalError('');
    setRows([]);
    setPhase(existingClip ? 'delivering' : 'exporting');
    const abortController = new AbortController();
    abortRef.current = abortController;
    try {
      const clipFiles: LocalClipFile[] = existingClip ? [existingClip] : [];
      if (!existingClip && selectedFile) {
        const exported = await exportVideoClipsLocally({
          videoFile: selectedFile,
          clips: task.clips,
          videoStartOffset: task.video_start_offset,
          keepClipFiles: true,
          signal: abortController.signal,
          onProgress: setProgress,
        });
        clipFiles.push(...(exported.clipFiles ?? []));
      }
      if (clipFiles.length === 0) throw new Error('没有生成可交付的切片文件');

      // 第二步：逐段上传真实 MP4 二进制到 05（经 03 后端服务身份代理）。
      setPhase('delivering');
      setProgress(null);
      const nextRows: DeliveryRow[] = [];
      for (const [i, clipFile] of clipFiles.entries()) {
        setProgress({
          stage: 'done',
          currentClip: i + 1,
          totalClips: clipFiles.length,
          message: `正在交付切片 ${i + 1} / ${clipFiles.length} 到素材中心`,
        });
        try {
          const result: ClipDeliveryResult = await deliverClip({
            taskId: task.id,
            clipIndex: clipFile.clipIndex,
            skuCode: selectedSku.sku,
            blob: clipFile.blob,
            filename: clipFile.outputName,
          });
          nextRows.push({
            clipIndex: clipFile.clipIndex,
            title: clipFile.title,
            status: result.created ? 'delivered' : 'idempotent',
            detail: `${result.product_name ?? ''} · SKU ${result.sku_code ?? selectedSku.sku} · 待审核`,
            deliveryId: result.delivery_id,
            sha256: result.file_sha256,
          });
        } catch (error) {
          nextRows.push({
            clipIndex: clipFile.clipIndex,
            title: clipFile.title,
            status: errorStatus(error) === 409 ? 'conflict' : 'failed',
            detail: errorDetail(error),
          });
        }
        setRows([...nextRows]);
      }
      setPhase('done');
    } catch (error) {
      if (error instanceof DOMException && error.name === 'AbortError') {
        setFatalError('已取消切片，未交付任何文件');
      } else {
        setFatalError(errorDetail(error));
      }
      setPhase('idle');
    } finally {
      setBusy(false);
      setProgress(null);
      abortRef.current = null;
    }
  };

  const canStart = !!selectedSku && !busy && (
    (!!singleClip && !!exportedFile)
    || (!!selectedFile && !!selectionResult?.isVideoLike)
  );

  return (
    <div
      className="fixed inset-0 bg-black/60 backdrop-blur-sm flex items-center justify-center z-50"
      onClick={() => !busy && onClose()}
    >
      <div
        className="bg-slate-800 border border-slate-700 rounded-2xl p-6 w-[560px] max-w-[94vw] max-h-[90vh] overflow-y-auto shadow-2xl"
        onClick={(event) => event.stopPropagation()}
      >
        <h3 className="text-lg font-bold mb-1">📦 交付到素材中心</h3>
        <p className="text-sm text-slate-400 mb-4">
          选择商品 SKU 并交付本任务的 MP4 切片到 05 素材中心。素材进入待审核状态。
        </p>

        {/* SKU 搜索与选择 */}
        <div className="mb-4">
          <label className="text-xs text-slate-400 block mb-1">关联商品 SKU（共享平台真实目录）</label>
          <div className="flex gap-2">
            <input
              value={skuQuery}
              onChange={(event) => setSkuQuery(event.target.value)}
              onKeyDown={(event) => event.key === 'Enter' && handleSearch()}
              placeholder="输入商品名 / SKU 编码搜索"
              disabled={busy}
              className="flex-1 px-3 py-2 rounded-lg bg-slate-900 border border-slate-600 text-sm text-white placeholder:text-slate-500 focus:border-violet-500 outline-none"
            />
            <button
              type="button"
              onClick={handleSearch}
              disabled={busy || searching || !skuQuery.trim()}
              className="px-4 py-2 rounded-lg bg-violet-600 hover:bg-violet-500 disabled:bg-slate-600 text-white text-sm transition-colors"
            >
              {searching ? '搜索中…' : '搜索'}
            </button>
          </div>
          {searchError && <p className="text-xs text-amber-300 mt-1">{searchError}</p>}
          {skuResults.length > 0 && !selectedSku && (
            <div className="mt-2 max-h-40 overflow-y-auto rounded-lg border border-slate-700 divide-y divide-slate-700">
              {skuResults.map((item) => (
                <button
                  key={`${item.product_id}-${item.sku}`}
                  type="button"
                  disabled={busy}
                  onClick={() => setSelectedSku(item)}
                  className="w-full text-left px-3 py-2 hover:bg-slate-700/60 transition-colors"
                >
                  <p className="text-sm text-white">{item.name}</p>
                  <p className="text-xs text-slate-400">SKU {item.sku} · {item.category}</p>
                </button>
              ))}
            </div>
          )}
          {selectedSku && (
            <div className="mt-2 flex items-center justify-between rounded-lg bg-violet-500/10 border border-violet-500/30 px-3 py-2">
              <p className="text-sm text-violet-200">
                {selectedSku.name} <span className="text-xs text-slate-400">SKU {selectedSku.sku}</span>
              </p>
              {!busy && (
                <button
                  type="button"
                  onClick={() => setSelectedSku(null)}
                  className="text-xs text-slate-400 hover:text-white"
                >
                  重选
                </button>
              )}
            </div>
          )}
        </div>

        {/* 原视频选择 */}
        <div className="mb-4">
          <label className="text-xs text-slate-400 block mb-1">本任务原视频（本地切片用，不会整段上传）</label>
          <input
            ref={fileInputRef}
            type="file"
            accept="video/*,.mkv,.flv,.avi,.wmv,.ts,.m4v"
            className="hidden"
            disabled={busy}
            onChange={(event) => {
              const file = event.target.files?.[0] ?? null;
              setSelectedFile(file);
              if (file) setExportedFile(null);
              event.target.value = '';
            }}
          />
          <button
            type="button"
            disabled={busy}
            onClick={() => fileInputRef.current?.click()}
            className="w-full rounded-xl border-2 border-dashed border-slate-600 bg-slate-900/70 hover:border-slate-500 px-4 py-3 text-left transition-colors"
          >
            {selectedFile ? (
              <span className="text-sm text-white break-all">
                {selectedFile.name}
                <span className="text-xs text-slate-400 ml-2">{formatFileSize(selectedFile.size)}</span>
              </span>
            ) : (
              <span className="text-sm text-slate-400">
                点击选择视频文件（建议：<span className="text-violet-300">{task.video_filename}</span>）
              </span>
            )}
          </button>
          {selectionResult?.warning && (
            <p className="text-xs text-amber-300 mt-1">{selectionResult.warning}</p>
          )}
        </div>

        {singleClip && (
          <label className="mb-4 block text-xs text-slate-400">
            复用本任务已导出的 MP4 切片（请先从 ZIP 解压）
            <input
              type="file"
              accept="video/mp4,.mp4"
              disabled={busy}
              className="mt-2 block w-full text-sm text-slate-300"
              onChange={(event) => {
                const file = event.target.files?.[0] ?? null;
                event.target.value = '';
                setExportedFile(null);
                setFatalError('');
                if (!file) return;
                if (!/\.mp4$/i.test(file.name) || file.size === 0) {
                  setFatalError('请选择本任务已导出的有效 MP4 切片');
                  return;
                }
                setSelectedFile(null);
                setExportedFile(file);
              }}
            />
            {exportedFile && <span className="mt-2 block break-all">{exportedFile.name}</span>}
          </label>
        )}

        {/* 进度 */}
        {progress && (
          <div className="mb-4 rounded-xl bg-slate-900/80 border border-slate-700 px-4 py-3">
            <p className="text-sm text-violet-300">{progress.message}</p>
          </div>
        )}
        {fatalError && (
          <p className="text-xs text-rose-300 bg-rose-500/10 border border-rose-500/20 rounded-lg px-3 py-2 mb-4">
            {fatalError}
          </p>
        )}

        {/* 交付结果 */}
        {rows.length > 0 && (
          <div className="mb-4 space-y-2">
            {rows.map((row) => (
              <div
                key={row.clipIndex}
                className="rounded-lg bg-slate-900/70 border border-slate-700 px-3 py-2"
              >
                <p className="text-sm text-white">
                  {STATUS_LABEL[row.status]} · 切片 {row.clipIndex} {row.title}
                </p>
                <p className="text-xs text-slate-400 break-all">{row.detail}</p>
                {row.sha256 && (
                  <p className="text-[10px] text-slate-500 break-all">SHA-256 {row.sha256}</p>
                )}
              </div>
            ))}
            {phase === 'done' && (
              <p className="text-xs text-slate-400">
                可前往 05 素材中心（门户 → AI 素材中心 → 素材治理）查看并人工审核。
              </p>
            )}
          </div>
        )}

        <div className="flex gap-3 justify-end">
          {busy && phase === 'exporting' ? (
            <button
              type="button"
              onClick={() => abortRef.current?.abort()}
              className="px-4 py-2 text-sm text-amber-300 hover:text-amber-200 transition-colors"
            >
              取消切片
            </button>
          ) : (
            <button
              type="button"
              onClick={onClose}
              disabled={busy}
              className="px-4 py-2 text-sm text-slate-400 hover:text-white disabled:opacity-50 transition-colors"
            >
              关闭
            </button>
          )}
          <button
            type="button"
            disabled={!canStart}
            onClick={handleDeliver}
            className="px-5 py-2 bg-violet-600 hover:bg-violet-500 disabled:bg-slate-600 text-white rounded-lg text-sm font-medium transition-colors"
          >
            {busy ? '交付中…' : phase === 'done' ? '重新交付（幂等）'
              : exportedFile ? '交付已导出的切片' : '开始切片并交付'}
          </button>
        </div>
      </div>
    </div>
  );
}
