import { useQuery, useQueryClient } from "@tanstack/react-query";
import { createContext, ReactNode, useCallback, useContext, useEffect, useRef, useState } from "react";
import { api, API_URL, Me, tokens } from "./api";

interface Ctx {
  me: Me | null; loading: boolean;
  login: (email: string, password: string) => Promise<Me>;
  loginWithGoogle: (credential: string) => Promise<Me>;
  register: (p: { email: string; password: string; full_name: string; role: string; company_name?: string }) => Promise<Me>;
  logout: () => void;
  lastEvent: any;
}
const AuthCtx = createContext<Ctx>(null as unknown as Ctx);
export const useAuth = () => useContext(AuthCtx);

export function AuthProvider({ children }: { children: ReactNode }) {
  const qc = useQueryClient();
  const [hasToken, setHasToken] = useState(!!tokens.access);
  const [lastEvent, setLastEvent] = useState<any>(null);
  const { data: me, isLoading } = useQuery({
    queryKey: ["me"], enabled: hasToken, retry: false,
    queryFn: async () => (await api.get<Me>("/users/me")).data,
  });

  // Logout wipes every cached query and does a hard navigation so nothing from the previous user can linger.
  const logout = useCallback(() => {
    tokens.clear(); setHasToken(false);
    qc.cancelQueries(); qc.clear();
    if (location.pathname !== "/login") window.location.replace("/login");
  }, [qc]);
  useEffect(() => { window.addEventListener("hc-logout", logout); return () => window.removeEventListener("hc-logout", logout); }, [logout]);

  // real-time channel: notifications + chat messages
  const ws = useRef<WebSocket | null>(null);
  useEffect(() => {
    if (!me || !tokens.access) return;
    const base = API_URL.startsWith("http") ? API_URL.replace(/^http/, "ws") : `${location.protocol === "https:" ? "wss" : "ws"}://${location.host}${API_URL}`;
    let closed = false;
    const connect = () => {
      const sock = new WebSocket(`${base}/ws/chat?token=${tokens.access}`);
      ws.current = sock;
      sock.onmessage = (ev) => {
        try {
          const data = JSON.parse(ev.data);
          setLastEvent(data);
          if (data.type === "notification") { qc.invalidateQueries({ queryKey: ["notifications"] }); qc.invalidateQueries({ queryKey: ["unread"] }); }
          if (data.type === "group_message") { qc.invalidateQueries({ queryKey: ["groups"] }); qc.invalidateQueries({ queryKey: ["group-thread"] }); qc.invalidateQueries({ queryKey: ["unread"] }); }
          if (data.type === "message") { qc.invalidateQueries({ queryKey: ["unread"] }); qc.invalidateQueries({ queryKey: ["conversations"] }); qc.invalidateQueries({ queryKey: ["thread"] }); }
        } catch { /* ignore malformed */ }
      };
      sock.onclose = () => { if (!closed) setTimeout(connect, 4000); };
    };
    connect();
    return () => { closed = true; ws.current?.close(); };
  }, [me?.id, qc]); // eslint-disable-line react-hooks/exhaustive-deps

  // After any sign-in: drop the previous user's cache, load the new profile, and only then let the UI continue.
  const startSession = async (data: { access_token: string; refresh_token: string }): Promise<Me> => {
    tokens.set(data.access_token, data.refresh_token);
    await qc.cancelQueries();
    qc.clear();
    const profile = await qc.fetchQuery({ queryKey: ["me"], queryFn: async () => (await api.get<Me>("/users/me")).data, staleTime: 0 });
    setHasToken(true);
    return profile;
  };
  const login: Ctx["login"] = async (email, password) => startSession((await api.post("/auth/login", { email, password })).data);
  const loginWithGoogle: Ctx["loginWithGoogle"] = async (credential) => startSession((await api.post("/auth/google", { credential })).data);
  const register: Ctx["register"] = async (p) => startSession((await api.post("/auth/register", p)).data);

  return <AuthCtx.Provider value={{ me: me ?? null, loading: hasToken && isLoading, login, loginWithGoogle, register, logout, lastEvent }}>{children}</AuthCtx.Provider>;
}
