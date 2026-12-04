import React from 'react';

class ErrorBoundary extends React.Component {
  state = { hasError: false };

  static getDerivedStateFromError() {
    return { hasError: true };
  }

  render() {
    if (this.state.hasError) {
      return (
        <div className="flex min-h-screen items-center justify-center bg-[#0b0f19] p-6 text-center text-white">
          <div>
            <h1 className="text-xl font-bold">This page could not be displayed.</h1>
            <p className="mt-2 text-sm text-slate-400">Please go back and try again.</p>
          </div>
        </div>
      );
    }
    return this.props.children;
  }
}

export default ErrorBoundary;
