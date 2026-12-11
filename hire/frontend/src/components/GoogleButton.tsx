import { useQuery } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";

declare global { interface Window { google?: any } }

const GSI = "https://accounts.google.com/gsi/client";
let gsiPromise: Promise<void> | null = null;
function loadGsi(): Promise<void> {
  if (window.google?.accounts?.id) return Promise.resolve();
  gsiPromise ??= new Promise((resolve, reject) => {
    const s = document.createElement("script");
    s.src = GSI; s.async = true; s.defer = true;
    s.onload = () => resolve(); s.onerror = () => { gsiPromise = null; reject(new Error("Could not load Google sign-in")); };
    document.head.appendChild(s);
  });
  return gsiPromise;
}

function GoogleG() {
  return (
    <svg viewBox="0 0 48 48" className="h-5 w-5" aria-hidden>
      <path fill="#EA4335" d="M24 9.5c3.5 0 6.6 1.2 9.1 3.6l6.8-6.8C35.9 2.4 30.4 0 24 0 14.6 0 6.5 5.4 2.6 13.2l7.9 6.1C12.4 13.6 17.7 9.5 24 9.5z" />
      <path fill="#4285F4" d="M46.5 24.5c0-1.6-.1-3.1-.4-4.5H24v9h12.7c-.6 3-2.3 5.5-4.8 7.2l7.5 5.8c4.4-4.1 7.1-10.1 7.1-17.5z" />
      <path fill="#FBBC05" d="M10.5 28.7a14.5 14.5 0 0 1 0-9.4l-7.9-6.1a24 24 0 0 0 0 21.6l7.9-6.1z" />
      <path fill="#34A853" d="M24 48c6.5 0 11.9-2.1 15.9-5.8l-7.5-5.8c-2.1 1.4-4.8 2.3-8.4 2.3-6.3 0-11.6-4.1-13.5-9.8l-7.9 6.1C6.5 42.6 14.6 48 24 48z" />
    </svg>
  );
}

/** "Continue with Google". Uses Google Identity Services when the server has GOOGLE_CLIENT_ID; otherwise explains what is missing. */
export function GoogleButton({ onCredential, onError }: { onCredential: (credential: string) => void; onError: (m: string) => void }) {
  const cfg = useQuery({ queryKey: ["auth-config"], queryFn: async () => (await api.get<{ google_client_id: string | null }>("/auth/config")).data, staleTime: Infinity });
  const box = useRef<HTMLDivElement>(null);
  const [ready, setReady] = useState(false);
  const clientId = cfg.data?.google_client_id;

  useEffect(() => {
    if (!clientId || !box.current) return;
    let cancelled = false;
    loadGsi().then(() => {
      if (cancelled || !box.current) return;
      window.google.accounts.id.initialize({ client_id: clientId, callback: (r: { credential?: string }) => (r.credential ? onCredential(r.credential) : onError("Google sign-in was cancelled")) });
      window.google.accounts.id.renderButton(box.current, { theme: "outline", size: "large", shape: "pill", text: "continue_with", width: Math.min(360, box.current.clientWidth || 360) });
      setReady(true);
    }).catch((e) => onError(e.message));
    return () => { cancelled = true; };
  }, [clientId]); // eslint-disable-line react-hooks/exhaustive-deps

  if (clientId) return <div ref={box} className="flex min-h-[44px] w-full justify-center" aria-busy={!ready} />;
  return (
    <div>
      <button type="button" onClick={() => onError("Google sign-in is not set up yet. The site owner must add GOOGLE_CLIENT_ID to the server settings (see README).")}
        className="flex w-full items-center justify-center gap-3 rounded-full border border-neutral-300 bg-white px-5 py-3 text-sm font-medium text-neutral-800 transition hover:bg-neutral-50">
        <GoogleG /> Continue with Google
      </button>
    </div>
  );
}
