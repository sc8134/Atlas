import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router-dom";

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

import { App } from "./App";
import { ErrorBoundary } from "./components/ErrorBoundary";
import "./index.css";

const client = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 500,
    },
  },
});

const container = document.getElementById("root");
if (container === null) {
  throw new Error("the Atlas renderer root element is missing");
}

createRoot(container).render(
  <StrictMode>
    <QueryClientProvider client={client}>
      <ErrorBoundary>
        <BrowserRouter>
          <App />
        </BrowserRouter>
      </ErrorBoundary>
    </QueryClientProvider>
  </StrictMode>,
);
