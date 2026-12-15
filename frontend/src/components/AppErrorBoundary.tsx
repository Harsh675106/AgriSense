import React from "react";
import { RefreshCw, TriangleAlert } from "lucide-react";

const CHUNK_ERROR = /Failed to fetch dynamically imported module|Importing a module script failed|error loading dynamically imported module|Loading chunk .* failed/i;
const RELOAD_FLAG = "agrisense_chunk_reload";

interface State {
  error: Error | null;
}

/**
 * Catches errors while rendering a page so the app shows a message instead of a blank screen.
 * If a page's code failed to download (e.g. the dev server or a deploy replaced it), reload once.
 */
class AppErrorBoundary extends React.Component<{ children: React.ReactNode }, State> {
  state: State = { error: null };

  static getDerivedStateFromError(error: Error): State {
    return { error };
  }

  componentDidCatch(error: Error) {
    // Reload at most once every 30 s so a page that keeps failing can't loop
    const lastReload = Number(sessionStorage.getItem(RELOAD_FLAG) || 0);
    if (CHUNK_ERROR.test(error?.message || "") && Date.now() - lastReload > 30_000) {
      sessionStorage.setItem(RELOAD_FLAG, String(Date.now()));
      window.location.reload();
      return;
    }
    console.error("Page crashed:", error);
  }

  render() {
    const { error } = this.state;
    if (!error) return this.props.children;

    const isChunk = CHUNK_ERROR.test(error.message || "");
    return (
      <div className="empty-state" role="alert" style={{ margin: "24px auto", maxWidth: 560 }}>
        <div className="empty-state-icon" style={{ background: "var(--danger-bg)", color: "var(--danger)" }}>
          <TriangleAlert size={24} />
        </div>
        <div>
          <h4 className="empty-state-title">
            {isChunk ? "This page couldn't load" : "Something went wrong on this page"}
          </h4>
          <p className="empty-state-text">
            {isChunk
              ? "The app was updated while it was open. Reload to get the latest version."
              : error.message || "An unexpected error occurred."}
          </p>
        </div>
        <button type="button" className="btn" onClick={() => window.location.reload()}>
          <RefreshCw size={15} />
          Reload page
        </button>
      </div>
    );
  }
}

export default AppErrorBoundary;
