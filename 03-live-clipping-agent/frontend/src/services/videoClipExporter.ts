import { FFmpeg } from '@ffmpeg/ffmpeg';
import { zipSync } from 'fflate';

import {
  buildLocalClipSpecs,
  type LocalClipExportFailure,
} from '../utils/localClipExport';
import {
  cleanupFfmpegPaths,
  createAbortError,
  createSharedFFmpegRuntime,
  ensureDir,
  mountWorkerFile,
  throwIfAborted,
  watchAbort,
} from './ffmpegRuntime';

export interface LocalClipExportProgress {
  stage: 'loading' | 'reading' | 'clipping' | 'zipping' | 'done';
  currentClip: number;
  totalClips: number;
  message: string;
}

interface ExportVideoClipsLocallyOptions {
  mode?: 'precise' | 'fast';
  videoFile: File;
  clips: Array<{
    clip_index: number;
    title: string;
    start_time: number;
    end_time: number;
  }>;
  videoStartOffset?: number;
  onProgress?: (progress: LocalClipExportProgress) => void;
  signal?: AbortSignal;
  // Stage 5：显式开启后额外保留每段切片的真实 MP4 Blob，供交付到 05 素材中心；
  // 默认关闭，既有 ZIP 导出行为完全不变。
  keepClipFiles?: boolean;
}

export interface LocalClipFile {
  clipIndex: number;
  title: string;
  outputName: string;
  blob: Blob;
}

interface LocalClipExportResult {
  blob: Blob;
  succeeded: number;
  failed: LocalClipExportFailure[];
  clipFiles?: LocalClipFile[];
}

const clipExporterRuntime = createSharedFFmpegRuntime<FFmpeg>();

export async function exportVideoClipsLocally({
  mode = 'precise',
  videoFile,
  clips,
  videoStartOffset = 0,
  onProgress,
  signal,
  keepClipFiles = false,
}: ExportVideoClipsLocallyOptions): Promise<LocalClipExportResult> {
  const ffmpeg = await clipExporterRuntime.getFFmpeg({
    onLoadProgress: (message) => {
      onProgress?.({
        stage: 'loading',
        currentClip: 0,
        totalClips: 0,
        message,
      });
    },
    loadingMessage: '正在加载本地切片引擎',
    readyMessage: null,
    signal,
  });
  const clipSpecs = buildLocalClipSpecs(clips, videoStartOffset);
  const failed: LocalClipExportFailure[] = [];
  const clipFiles: LocalClipFile[] = [];
  const archiveEntries: Record<string, Uint8Array> = {};
  const inputDir = '/input';
  const outputDir = '/output';
  let aborted = false;

  const stopWatchingAbort = watchAbort(signal, () => {
    aborted = true;
    ffmpeg.terminate();
    clipExporterRuntime.reset();
  });

  try {
    throwIfAborted(signal);

    onProgress?.({
      stage: 'reading',
      currentClip: 0,
      totalClips: clipSpecs.length,
      message: '正在读取视频文件',
    });

    await ensureDir(ffmpeg, inputDir);
    await ensureDir(ffmpeg, outputDir);
    const inputPath = await mountWorkerFile(ffmpeg, videoFile, inputDir);

    for (const [index, clip] of clipSpecs.entries()) {
      throwIfAborted(signal);

      onProgress?.({
        stage: 'clipping',
        currentClip: index + 1,
        totalClips: clipSpecs.length,
        message: `正在切片 ${index + 1} / ${clipSpecs.length}`,
      });

      const outputPath = `${outputDir}/${clip.outputName}`;

      try {
        // stream copy只能从关键帧复制，且make_zero会平移负DTS导致时长增长。
        // 默认解码后seek并重新编码；保留fast模式给接受关键帧误差的大文件场景。
        const args = mode === 'fast'
          ? ['-ss', clip.startTime.toFixed(3), '-i', inputPath, '-t', clip.duration.toFixed(3),
             '-c', 'copy', '-avoid_negative_ts', 'make_zero']
          : ['-i', inputPath, '-ss', clip.startTime.toFixed(3), '-t', clip.duration.toFixed(3),
             '-c:v', 'libx264', '-preset', 'ultrafast', '-crf', '20', '-pix_fmt', 'yuv420p',
             '-c:a', 'aac', '-movflags', '+faststart'];
        const exitCode = await ffmpeg.exec(
          [...args, '-y', outputPath],
          -1,
          { signal },
        );

        if (exitCode !== 0) {
          throw new Error(`ffmpeg exit code ${exitCode}`);
        }

        const fileData = await ffmpeg.readFile(outputPath, 'binary', { signal });
        const bytes = new Uint8Array(fileData as Uint8Array);
        archiveEntries[clip.outputName] = bytes;
        if (keepClipFiles) {
          // 保留真实切片二进制（非文件名引用），交付时上传的就是这份 MP4 内容。
          clipFiles.push({
            clipIndex: clip.clipIndex,
            title: clip.title,
            outputName: clip.outputName,
            blob: new Blob([bytes], { type: 'video/mp4' }),
          });
        }
        await ffmpeg.deleteFile(outputPath);
      } catch (error) {
        if (signal?.aborted) {
          throw createAbortError();
        }

        failed.push({
          clipIndex: clip.clipIndex,
          title: clip.title,
          reason: error instanceof Error ? error.message : String(error),
        });
      }
    }

    if (Object.keys(archiveEntries).length === 0) {
      throw new Error('所有片段导出失败，未生成可下载文件');
    }

    onProgress?.({
      stage: 'zipping',
      currentClip: clipSpecs.length,
      totalClips: clipSpecs.length,
      message: '正在打包 ZIP',
    });

    const zipBytes = zipSync(archiveEntries);
    const zipBuffer = new Uint8Array(zipBytes);
    const result: LocalClipExportResult = {
      blob: new Blob([zipBuffer.buffer], { type: 'application/zip' }),
      succeeded: Object.keys(archiveEntries).length,
      failed,
      ...(keepClipFiles ? { clipFiles } : {}),
    };

    onProgress?.({
      stage: 'done',
      currentClip: clipSpecs.length,
      totalClips: clipSpecs.length,
      message: '准备下载',
    });

    return result;
  } catch (error) {
    if (aborted || signal?.aborted) {
      throw createAbortError();
    }
    throw error;
  } finally {
    stopWatchingAbort();

    await cleanupFfmpegPaths(ffmpeg, {
      mounts: [inputDir],
      directories: [outputDir, inputDir],
    });

    if (aborted || signal?.aborted) {
      clipExporterRuntime.reset();
    }
  }
}
