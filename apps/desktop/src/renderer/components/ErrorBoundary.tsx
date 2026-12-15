import { Component, type ErrorInfo, type ReactNode } from "react";

interface ErrorBoundaryProps {
  children: ReactNode;
}

interface ErrorBoundaryState {
  message: string | null;
}

export class ErrorBoundary extends Component<ErrorBoundaryProps, ErrorBoundaryState> {
  override state: ErrorBoundaryState = { message: null };

  static getDerivedStateFromError(error: unknown): ErrorBoundaryState {
    return { message: error instanceof Error ? error.message : String(error) };
  }

  override componentDidCatch(error: Error, info: ErrorInfo): void {
    console.error("renderer failure", error, info.componentStack);
  }

  override render(): ReactNode {
    if (this.state.message !== null) {
      return (
        <div className="mx-auto max-w-xl p-8">
          <h1 className="text-xl font-semibold text-rose-300">Atlas hit an unexpected error</h1>
          <p className="mt-2 text-sm text-slate-300">{this.state.message}</p>
          <button
            className="mt-4 rounded bg-slate-800 px-4 py-2 text-sm font-medium text-slate-100 hover:bg-slate-700"
            onClick={() => window.location.reload()}
            type="button"
          >
            Reload Atlas
          </button>
        </div>
      );
    }
    return this.props.children;
  }
}
