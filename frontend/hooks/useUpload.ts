"use client";
import { useState, useCallback } from "react";
import { useProcessingStore } from "@/store/processing";

const API_BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8001";

type UploadStep = "idle" | "uploading" | "transcribing" | "analysing" | "done" | "error";

interface UseUploadResult {
  step: UploadStep;
  progress: number;
  errorMsg: string | null;
  upload: (videoId: string, file: File) => Promise<void>;
}

export function useUpload(onDone?: () => void): UseUploadResult {
  const [step, setStep] = useState<UploadStep>("idle");
  const [progress, setProgress] = useState(0);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const { startJob, setProgress: storeProgress, finishJob, failJob } = useProcessingStore();

  const upload = useCallback(async (videoId: string, file: File) => {
    setErrorMsg(null);
    setStep("uploading");
    startJob("uploading", videoId);

    try {
      // 1. Upload
      const form = new FormData();
      form.append("file", file);
      const upRes = await fetch(`${API_BASE}/api/upload/${videoId}`, {
        method: "POST",
        body: form,
      });
      if (!upRes.ok) throw new Error(`Upload failed: ${upRes.status}`);
      setProgress(33);
      storeProgress(33);

      // 2. Transcribe
      setStep("transcribing");
      startJob("transcribing", videoId);
      const trRes = await fetch(`${API_BASE}/api/transcribe/${videoId}`, { method: "POST" });
      if (!trRes.ok) throw new Error(`Transcription failed: ${trRes.status}`);
      setProgress(66);
      storeProgress(66);

      // 3. Analyse
      setStep("analysing");
      startJob("analysing", videoId);
      const anRes = await fetch(`${API_BASE}/api/analyse/${videoId}`, { method: "POST" });
      if (!anRes.ok) throw new Error(`Analysis failed: ${anRes.status}`);
      setProgress(100);
      storeProgress(100);

      setStep("done");
      finishJob();
      onDone?.();
    } catch (e: unknown) {
      const msg = e instanceof Error ? e.message : "Upload failed";
      setErrorMsg(msg);
      setStep("error");
      failJob(msg);
    }
  }, [onDone]);

  return { step, progress, errorMsg, upload };
}
