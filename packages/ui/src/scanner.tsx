'use client';

import { useEffect, useRef, useState, type ReactNode } from 'react';
import { Icon } from './components';

/**
 * Full-screen QR scanner.
 * Uses the browser BarcodeDetector when present and falls back to the bundled jsQR decoder.
 */
export function Scanner({
  onDetect,
  hint,
  footer,
  paused = false,
}: {
  onDetect: (text: string) => void;
  hint?: string;
  footer?: ReactNode;
  paused?: boolean;
}) {
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const onDetectRef = useRef(onDetect);
  const pausedRef = useRef(paused);
  const [error, setError] = useState<string | null>(null);
  const [torchOn, setTorchOn] = useState(false);
  const [mode, setMode] = useState<'native' | 'jsqr' | ''>('');

  onDetectRef.current = onDetect;
  pausedRef.current = paused;

  useEffect(() => {
    let cancelled = false;
    let timer: number | undefined;
    let detector: { detect: (source: CanvasImageSource) => Promise<{ rawValue: string }[]> } | null = null;
    let jsqrFn: ((data: Uint8ClampedArray, width: number, height: number, options?: object) => { data: string } | null) | null = null;
    let canvas: HTMLCanvasElement | null = null;
    let ctx: CanvasRenderingContext2D | null = null;
    let lastText = '';
    let lastAt = 0;

    async function start() {
      if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
        setError('Camera not available in this browser. Type the code instead.');
        return;
      }
      try {
        const stream = await navigator.mediaDevices.getUserMedia({
          video: { facingMode: { ideal: 'environment' }, width: { ideal: 1280 }, height: { ideal: 720 } },
          audio: false,
        });
        if (cancelled) {
          stream.getTracks().forEach((track) => track.stop());
          return;
        }
        streamRef.current = stream;
        const video = videoRef.current;
        if (!video) return;
        video.srcObject = stream;
        try {
          await video.play();
        } catch {
          /* autoplay is muted and inline, so this is rare */
        }
        const NativeDetector = (window as unknown as { BarcodeDetector?: new (opts: { formats: string[] }) => { detect: (s: CanvasImageSource) => Promise<{ rawValue: string }[]> } }).BarcodeDetector;
        if (NativeDetector) {
          try {
            detector = new NativeDetector({ formats: ['qr_code'] });
            setMode('native');
          } catch {
            detector = null;
          }
        }
        if (!detector) {
          const mod = await import('jsqr');
          jsqrFn = (mod.default ?? mod) as typeof jsqrFn;
          setMode('jsqr');
        }

        const tick = async () => {
          if (cancelled) return;
          if (!pausedRef.current && video.readyState >= 2) {
            let text: string | null = null;
            try {
              if (detector) {
                const codes = await detector.detect(video);
                if (codes && codes.length > 0) text = codes[0].rawValue;
              } else if (jsqrFn) {
                const w = video.videoWidth;
                const h = video.videoHeight;
                if (w > 0 && h > 0) {
                  const targetWidth = Math.min(w, 640);
                  if (!canvas) {
                    canvas = document.createElement('canvas');
                    ctx = canvas.getContext('2d', { willReadFrequently: true });
                  }
                  if (canvas && ctx) {
                    if (canvas.width !== targetWidth) {
                      canvas.width = targetWidth;
                      canvas.height = Math.round((h * targetWidth) / w);
                    }
                    ctx.drawImage(video, 0, 0, canvas.width, canvas.height);
                    const image = ctx.getImageData(0, 0, canvas.width, canvas.height);
                    const result = jsqrFn(image.data, image.width, image.height, { inversionAttempts: 'dontInvert' });
                    if (result && result.data) text = result.data;
                  }
                }
              }
            } catch {
              /* ignore a bad frame and keep scanning */
            }
            if (text) {
              const now = Date.now();
              if (text !== lastText || now - lastAt > 1500) {
                lastText = text;
                lastAt = now;
                onDetectRef.current(text);
              }
            }
          }
          timer = window.setTimeout(tick, 200);
        };
        tick();
      } catch {
        setError('Camera not available. Allow camera access or type the code instead.');
      }
    }

    start();
    return () => {
      cancelled = true;
      if (timer) window.clearTimeout(timer);
      if (streamRef.current) {
        streamRef.current.getTracks().forEach((track) => track.stop());
        streamRef.current = null;
      }
    };
  }, []);

  async function toggleTorch() {
    const stream = streamRef.current;
    if (!stream) return;
    const track = stream.getVideoTracks()[0];
    try {
      await track.applyConstraints({ advanced: [{ torch: !torchOn } as MediaTrackConstraintSet] });
      setTorchOn((value) => !value);
    } catch {
      setError('Torch is not available on this device.');
    }
  }

  return (
    <div className="scanner">
      <video ref={videoRef} playsInline muted aria-label="QR camera preview" />
      <div className="scan-frame">
        <span /><span /><span /><span />
      </div>
      <div className="scanner-top">
        {hint ? <span className="badge amber">{hint}</span> : <span />}
      </div>
      <div className="scanner-eye">{error ? '' : 'Hold the code inside the frame'}</div>
      <div className="scanner-bottom">
        {error ? <p className="scan-msg" role="alert">{error}</p> : null}
        <div className="row" style={{ justifyContent: 'space-between' }}>
          <button type="button" className="btn btn-secondary btn-inline" onClick={toggleTorch}>
            <Icon name="torch" size={20} /> {torchOn ? 'Torch off' : 'Torch'}
          </button>
          <span className="badge plain">{mode === 'native' ? 'Native scanner' : mode === 'jsqr' ? 'Fallback decoder' : 'Starting camera'}</span>
        </div>
        {footer}
      </div>
    </div>
  );
}
