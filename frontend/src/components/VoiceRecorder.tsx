import { useEffect, useRef, useState } from "react";
import { transcribe } from "../api/endpoints";
import { messageOf } from "../api/client";
import { useSession } from "../auth";
import { useI18n } from "../i18n";

// Saaras accepts up to 30 seconds per REST request (design section 17). Recording stops there.
export const MAX_RECORDING_MS = 30_000;

const MIME_CANDIDATES = ["audio/webm;codecs=opus", "audio/webm", "audio/ogg;codecs=opus"];

function pickMimeType(): string | undefined {
  if (typeof MediaRecorder === "undefined" || typeof MediaRecorder.isTypeSupported !== "function") {
    return undefined;
  }
  return MIME_CANDIDATES.find((type) => MediaRecorder.isTypeSupported(type));
}

type Phase = "idle" | "recording" | "sending";

interface VoiceRecorderProps {
  onText: (text: string) => void;
  disabled?: boolean;
}

/**
 * Records from the microphone with MediaRecorder, sends the clip to the backend, and hands the
 * transcript to the caller for review. The clip stays in memory and is not saved in the browser.
 */
export function VoiceRecorder({ onText, disabled = false }: VoiceRecorderProps) {
  const { t } = useI18n();
  const { token } = useSession();
  const [phase, setPhase] = useState<Phase>("idle");
  const [error, setError] = useState<string | null>(null);
  const recorderRef = useRef<MediaRecorder | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const chunksRef = useRef<Blob[]>([]);
  const timerRef = useRef<number | null>(null);
  const mountedRef = useRef(true);

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
      if (timerRef.current !== null) window.clearTimeout(timerRef.current);
      const recorder = recorderRef.current;
      if (recorder && recorder.state !== "inactive") {
        recorder.onstop = null;
        recorder.stop();
      }
      streamRef.current?.getTracks().forEach((track) => track.stop());
    };
  }, []);

  function releaseMicrophone(): void {
    streamRef.current?.getTracks().forEach((track) => track.stop());
    streamRef.current = null;
  }

  async function send(contentType: string): Promise<void> {
    const audio = new Blob(chunksRef.current, { type: contentType });
    chunksRef.current = [];
    setPhase("sending");
    try {
      const result = await transcribe(token, audio, contentType);
      if (!mountedRef.current) return;
      if (result.text) {
        onText(result.text);
      } else {
        setError(t("command.noSpeech"));
      }
    } catch (failure) {
      if (mountedRef.current) setError(messageOf(failure));
    } finally {
      if (mountedRef.current) setPhase("idle");
    }
  }

  function stop(): void {
    if (timerRef.current !== null) {
      window.clearTimeout(timerRef.current);
      timerRef.current = null;
    }
    const recorder = recorderRef.current;
    if (recorder && recorder.state !== "inactive") {
      recorder.stop();
    }
  }

  async function start(): Promise<void> {
    setError(null);
    if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") {
      setError(t("command.micUnsupported"));
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const mimeType = pickMimeType();
      const recorder = new MediaRecorder(stream, mimeType ? { mimeType } : undefined);
      streamRef.current = stream;
      recorderRef.current = recorder;
      chunksRef.current = [];
      recorder.ondataavailable = (event) => {
        if (event.data.size > 0) chunksRef.current.push(event.data);
      };
      recorder.onstop = () => {
        releaseMicrophone();
        void send(recorder.mimeType || mimeType || "audio/webm");
      };
      recorder.start();
      setPhase("recording");
      timerRef.current = window.setTimeout(stop, MAX_RECORDING_MS);
    } catch {
      releaseMicrophone();
      setError(t("command.micError"));
    }
  }

  const isRecording = phase === "recording";
  return (
    <div className="flex flex-col gap-2">
      {isRecording ? (
        <button
          type="button"
          onClick={stop}
          aria-pressed="true"
          className="inline-flex w-fit items-center gap-2 rounded-xl bg-rose-600 px-4 py-2 font-medium text-white hover:bg-rose-700"
        >
          <span aria-hidden="true" className="h-2.5 w-2.5 animate-pulse rounded-full bg-white" />
          {t("command.stop")}
        </button>
      ) : (
        <button
          type="button"
          onClick={() => void start()}
          disabled={disabled || phase !== "idle"}
          aria-pressed="false"
          className="w-fit rounded-xl border border-indigo-500 px-4 py-2 font-medium text-indigo-700 hover:bg-indigo-50 disabled:opacity-60 dark:text-indigo-200 dark:hover:bg-indigo-950"
        >
          {t("command.record")}
        </button>
      )}
      {isRecording && <p role="status" className="text-sm">{t("command.recording")}</p>}
      {phase === "sending" && <p role="status" className="text-sm">{t("command.transcribing")}</p>}
      {error && (
        <p role="alert" className="text-sm text-rose-700 dark:text-rose-300">
          {error}
        </p>
      )}
    </div>
  );
}
