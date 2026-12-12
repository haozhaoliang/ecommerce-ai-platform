import axios from 'axios';

import type { TaskDetail, TaskListItem } from '../types/task';
import { normalizeTaskDetailResponse } from '../utils/taskApi';

const api = axios.create({
  baseURL: '/api',
  timeout: 10000,
});

export interface TaskCreate {
  video_path: string;
  video_filename: string;
  video_start_offset?: number;
  video_duration?: number;
  scene_mode?: string;
}

export interface UploadResult {
  audio_path: string;
  original_filename: string;
  size_bytes: number;
}

/**
 * 上传音频到后端本地存储（浏览器端提取后的 MP3）
 */
export const uploadAudio = async (
  blob: Blob,
  filename: string,
  onProgress: (progress: number) => void,
  signal?: AbortSignal,
): Promise<UploadResult> => {
  const formData = new FormData();
  formData.append('file', blob, filename);

  const { data } = await api.post<UploadResult>('/upload/audio', formData, {
    headers: { 'Content-Type': 'multipart/form-data' },
    timeout: 0,
    signal,
    onUploadProgress: (event) => {
      if (event.total) {
        onProgress(Math.round((event.loaded / event.total) * 100));
      }
    },
  });

  return data;
};

/**
 * 上传完整视频到后端（保留作为 fallback）
 */
export const uploadVideo = async (
  file: File,
  onProgress: (progress: number) => void,
): Promise<{ video_path: string; video_filename: string; size_bytes: number }> => {
  const formData = new FormData();
  formData.append('file', file);

  const { data } = await api.post('/upload/video', formData, {
    headers: { 'Content-Type': 'multipart/form-data' },
    timeout: 0,
    onUploadProgress: (event) => {
      if (event.total) {
        onProgress(Math.round((event.loaded / event.total) * 100));
      }
    },
  });

  return data;
};

export const createTask = async (payload: TaskCreate): Promise<TaskDetail> => {
  const { data } = await api.post<TaskDetail>('/tasks', payload);
  return normalizeTaskDetailResponse(data);
};

export const getTasks = async (): Promise<TaskListItem[]> => {
  const { data } = await api.get<TaskListItem[]>('/tasks');
  return data;
};

export const getTask = async (taskId: string): Promise<TaskDetail> => {
  const { data } = await api.get<TaskDetail>(`/tasks/${taskId}`);
  return normalizeTaskDetailResponse(data);
};

export const retryTask = async (taskId: string): Promise<TaskDetail> => {
  const { data } = await api.post<TaskDetail>(`/tasks/${taskId}/retry`);
  return normalizeTaskDetailResponse(data);
};

export const renameTask = async (taskId: string, newFilename: string): Promise<TaskDetail> => {
  const { data } = await api.patch<TaskDetail>(`/tasks/${taskId}/rename`, { video_filename: newFilename });
  return normalizeTaskDetailResponse(data);
};

export const deleteTask = async (taskId: string): Promise<{message: string, id: string}> => {
  const { data } = await api.delete(`/tasks/${taskId}`);
  return data;
};



/**
 * 为指定切片生成爆款标题推荐
 */
export const generateViralTitles = async (
  clipId: string,
): Promise<{ clip_id: string; viral_titles: string[] }> => {
  const { data } = await api.post(`/clips/${clipId}/viral-titles`, null, {
    timeout: 30000,
  });
  return data;
};

/**
 * 为指定切片生成剪辑思路
 */
export const generateEditingGuide = async (
  clipId: string,
): Promise<{ clip_id: string; editing_guide: Record<string, unknown> }> => {
  const { data } = await api.post(`/clips/${clipId}/editing-guide`, null, {
    timeout: 45000,
  });
  return data;
};

// ── Stage 5：03 → 05 素材中心交付 ──────────────────────────────────────────
// 浏览器只与 03 后端通信；素材中心服务凭据由 03 后端持有，不下发前端。

/** 共享平台商品/SKU 目录条目（Stage 2 只读搜索契约，sku 即 sku_code）。 */
export interface DeliverySkuItem {
  product_id: string;
  sku: string;
  name: string;
  category: string;
  description: string;
  attributes: Record<string, unknown>;
}

/** 05 素材中心交付收据：含素材/资产ID、文件SHA-256与治理状态。 */
export interface ClipDeliveryResult {
  delivery_id: string;
  task_id: string;
  clip_index: number;
  version: number;
  product_id: string;
  product_code: string | null;
  product_name: string | null;
  sku_id: string;
  sku_code: string | null;
  material_id: number | null;
  asset_id: string | null;
  file_sha256: string;
  review_status: string | null;
  publish_status: string | null;
  created: boolean;
}

/** 搜索共享平台真实商品/SKU，供交付前选择关联目标。 */
export const searchDeliverySkus = async (query: string): Promise<DeliverySkuItem[]> => {
  const { data } = await api.get<{ items: DeliverySkuItem[] }>('/delivery/skus', {
    params: { query },
  });
  return data.items ?? [];
};

/** 把浏览器本地生成的真实 MP4 切片经 03 后端代理交付到 05（幂等由共享后端保证）。 */
export const deliverClip = async (params: {
  taskId: string;
  clipIndex: number;
  skuCode: string;
  blob: Blob;
  filename: string;
}): Promise<ClipDeliveryResult> => {
  const formData = new FormData();
  formData.append('task_id', params.taskId);
  formData.append('clip_index', String(params.clipIndex));
  formData.append('sku_code', params.skuCode);
  formData.append('file', params.blob, params.filename);

  const { data } = await api.post<ClipDeliveryResult>('/delivery/clips', formData, {
    headers: { 'Content-Type': 'multipart/form-data' },
    timeout: 0,
  });
  return data;
};

export default api;
