import { AuthCheckingPanel } from "@/components/AuthCheckingPanel";
import { AuthTimePanel } from "@/components/AuthTimePanel";

export default function RootLoading() {
  return (
    <main className="auth-page auth-console-page auth-login-console">
      <div className="auth-console-bg" aria-hidden>
        <span className="auth-worldline-track auth-worldline-track--one" />
        <span className="auth-worldline-track auth-worldline-track--two" />
        <span className="auth-worldline-track auth-worldline-track--three" />
      </div>
      <div className="auth-neural-field" aria-hidden />
      <div className="auth-star-field" aria-hidden />
      <AuthTimePanel className="auth-time-panel--login" />
      <AuthCheckingPanel />
    </main>
  );
}
