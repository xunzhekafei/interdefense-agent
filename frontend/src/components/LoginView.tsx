import { useState } from "react";

import { join, login } from "../api";

type Mode = "invite" | "login";

export default function LoginView({
  onSuccess,
}: {
  onSuccess: (user: string) => void;
}) {
  const [mode, setMode] = useState<Mode>("invite");
  const [code, setCode] = useState("");
  const [consent, setConsent] = useState(false);
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const submitInvite = async (event: React.FormEvent) => {
    event.preventDefault();
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      const state = await join(code.trim(), consent);
      onSuccess(state.user ?? "");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "进入失败，请重试");
    } finally {
      setBusy(false);
    }
  };

  const submitLogin = async (event: React.FormEvent) => {
    event.preventDefault();
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      const state = await login(username.trim(), password);
      onSuccess(state.user ?? "");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "登录失败");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="login-page">
      <div className="login-card">
        <span className="login-mark">i.</span>
        <h1>面试练习室</h1>
        <div className="login-tabs">
          <button
            type="button"
            className={mode === "invite" ? "active" : ""}
            onClick={() => {
              setMode("invite");
              setError("");
            }}
          >
            邀请码进入
          </button>
          <button
            type="button"
            className={mode === "login" ? "active" : ""}
            onClick={() => {
              setMode("login");
              setError("");
            }}
          >
            账号登录
          </button>
        </div>

        {mode === "invite" ? (
          <form onSubmit={submitInvite}>
            <p>输入邀请码即可开始，不需要注册账号。</p>
            <label>
              邀请码
              <input
                value={code}
                onChange={(event) => setCode(event.target.value)}
                placeholder="例如 AB3D7K9M"
                autoComplete="one-time-code"
                autoFocus
                required
              />
            </label>
            <label className="consent-check">
              <input
                type="checkbox"
                checked={consent}
                onChange={(event) => setConsent(event.target.checked)}
              />
              <span>
                我同意将本次练习的讲稿与问答用于试用统计；数据仅做匿名汇总，
                可在练习记录里随时删除。
              </span>
            </label>
            {error && (
              <p className="login-error" role="alert">
                {error}
              </p>
            )}
            <button
              className="primary"
              disabled={busy || !code.trim() || !consent}
            >
              {busy ? "正在进入…" : "进入练习"}
            </button>
          </form>
        ) : (
          <form onSubmit={submitLogin}>
            <p>管理员 / 评审账号登录</p>
            <label>
              用户名
              <input
                value={username}
                onChange={(event) => setUsername(event.target.value)}
                autoComplete="username"
                required
              />
            </label>
            <label>
              密码
              <input
                type="password"
                value={password}
                onChange={(event) => setPassword(event.target.value)}
                autoComplete="current-password"
                required
              />
            </label>
            {error && (
              <p className="login-error" role="alert">
                {error}
              </p>
            )}
            <button
              className="primary"
              disabled={busy || !username.trim() || !password}
            >
              {busy ? "正在登录…" : "登录"}
            </button>
          </form>
        )}
      </div>
    </div>
  );
}
