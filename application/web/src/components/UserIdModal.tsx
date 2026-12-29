import { FormEvent } from "react";
import { createPortal } from "react-dom";
import { formatBrandTitle } from "../formatBrandTitle";
import { BrandTitle } from "./BrandTitle";

interface Props {
  onSubmit: (userId: string) => void;
  error?: string | null;
  projectName?: string | null;
  loading?: boolean;
}

export function UserIdModal({ onSubmit, error, projectName, loading }: Props) {
  const title = formatBrandTitle(projectName ?? "agent");

  function handleSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (loading) return;
    const form = new FormData(e.currentTarget);
    const userId = String(form.get("user_id") ?? "").trim();
    if (!userId) return;
    onSubmit(userId);
  }

  return createPortal(
    <div className="auth-screen">
      <div className="auth-backdrop" aria-hidden="true" />
      <div
        className="modal-overlay auth-overlay"
        role="dialog"
        aria-modal="true"
        aria-labelledby="login-title"
      >
        <div className="auth-card">
          <div className="auth-card-glow" aria-hidden="true" />
          <div className="auth-brand-mark" aria-hidden="true" />
          <h2 id="login-title" aria-label={title}>
            <BrandTitle title={title} />
          </h2>
          <p className="auth-subtitle">시작하려면 User ID를 입력하세요.</p>
          {error && <p className="modal-error">{error}</p>}
          <form className="local-auth-bypass" onSubmit={handleSubmit}>
            <label className="auth-field" htmlFor="login-user-id">
              <span className="auth-field-label">User ID</span>
              <input
                id="login-user-id"
                name="user_id"
                placeholder="예: admin"
                autoComplete="username"
                autoFocus
                required
                disabled={loading}
              />
            </label>
            <button type="submit" className="auth-primary-btn" disabled={loading}>
              {loading ? "시작 중…" : "시작"}
            </button>
          </form>
        </div>
      </div>
    </div>,
    document.body,
  );
}
