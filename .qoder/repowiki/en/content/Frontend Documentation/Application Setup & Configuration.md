# Application Setup & Configuration

<cite>
**Referenced Files in This Document**
- [package.json](file://frontend/package.json)
- [vite.config.ts](file://frontend/vite.config.ts)
- [tsconfig.json](file://frontend/tsconfig.json)
- [tsconfig.app.json](file://frontend/tsconfig.app.json)
- [tsconfig.node.json](file://frontend/tsconfig.node.json)
- [main.tsx](file://frontend/src/main.tsx)
- [App.tsx](file://frontend/src/App.tsx)
</cite>

## Table of Contents
1. [Introduction](#introduction)
2. [Project Structure](#project-structure)
3. [Core Components](#core-components)
4. [Architecture Overview](#architecture-overview)
5. [Detailed Component Analysis](#detailed-component-analysis)
6. [Dependency Analysis](#dependency-analysis)
7. [Performance Considerations](#performance-considerations)
8. [Troubleshooting Guide](#troubleshooting-guide)
9. [Conclusion](#conclusion)

## Introduction
This document explains how the React frontend is initialized and configured using Vite and TypeScript, how the application boots via main.tsx and App.tsx, and how to set up the development environment, run the app locally, and understand build optimization. It also covers package dependencies, environment variables, and common setup issues.

## Project Structure
The frontend project uses a standard Vite + React + TypeScript layout:
- Entry point: src/main.tsx renders the root component into the DOM.
- Root component: src/App.tsx configures routing, data fetching (React Query), authentication context, and UI notifications.
- Build tooling: vite.config.ts configures plugins, aliases, dev server, and test runner options.
- TypeScript: tsconfig.json references app and node configs; tsconfig.app.json targets browser code; tsconfig.node.json targets Node-side config files.
- Scripts: package.json defines dev, build, preview, test, and utility scripts.

```mermaid
graph TB
A["package.json<br/>scripts & deps"] --> B["vite.config.ts<br/>plugins, alias, server, test"]
B --> C["src/main.tsx<br/>ReactDOM.createRoot"]
C --> D["src/App.tsx<br/>Router, Providers, Routes"]
E["tsconfig.json"] --> F["tsconfig.app.json"]
E --> G["tsconfig.node.json"]
H["index.html"] --> C
```

**Diagram sources**
- [package.json:6-12](file://frontend/package.json#L6-L12)
- [vite.config.ts:6-24](file://frontend/vite.config.ts#L6-L24)
- [main.tsx:1-11](file://frontend/src/main.tsx#L1-L11)
- [App.tsx:1-167](file://frontend/src/App.tsx#L1-L167)
- [tsconfig.json:1-14](file://frontend/tsconfig.json#L1-L14)
- [tsconfig.app.json:1-26](file://frontend/tsconfig.app.json#L1-L26)
- [tsconfig.node.json:1-17](file://frontend/tsconfig.node.json#L1-L17)

**Section sources**
- [package.json:1-55](file://frontend/package.json#L1-L55)
- [vite.config.ts:1-25](file://frontend/vite.config.ts#L1-L25)
- [tsconfig.json:1-14](file://frontend/tsconfig.json#L1-L14)
- [tsconfig.app.json:1-26](file://frontend/tsconfig.app.json#L1-L26)
- [tsconfig.node.json:1-17](file://frontend/tsconfig.node.json#L1-L17)
- [main.tsx:1-11](file://frontend/src/main.tsx#L1-L11)
- [App.tsx:1-167](file://frontend/src/App.tsx#L1-L167)

## Core Components
- Development server and scripts:
  - Dev server starts with Vite on port 5173 and exposes host true for network access.
  - Build pipeline runs TypeScript type-check then Vite production build.
  - Preview serves the built output locally.
  - Test runner uses Vitest with jsdom environment and a setup file.
- TypeScript configuration:
  - App code compiles with strict mode, JSX transform, ES modules, and path aliases.
  - Node-side config types are isolated from app code.
- Application bootstrap:
  - main.tsx creates a React root and mounts App under StrictMode.
  - App.tsx sets up QueryClient, AuthProvider, BrowserRouter, routes, and Toaster.

Key behaviors:
- Path alias @ maps to src directory for both Vite and TypeScript.
- Tests are global by default and use jsdom; CSS is disabled in tests.
- Default query client options reduce retries and window refetches.

**Section sources**
- [package.json:6-12](file://frontend/package.json#L6-L12)
- [package.json:14-53](file://frontend/package.json#L14-L53)
- [vite.config.ts:6-24](file://frontend/vite.config.ts#L6-L24)
- [tsconfig.app.json:1-26](file://frontend/tsconfig.app.json#L1-L26)
- [tsconfig.node.json:1-17](file://frontend/tsconfig.node.json#L1-L17)
- [main.tsx:1-11](file://frontend/src/main.tsx#L1-L11)
- [App.tsx:35-37](file://frontend/src/App.tsx#L35-L37)

## Architecture Overview
High-level boot flow from script execution to rendered UI:

```mermaid
sequenceDiagram
participant Dev as "Developer"
participant NPM as "npm/yarn/pnpm"
participant Vite as "Vite Dev Server"
participant TS as "TypeScript"
participant Main as "src/main.tsx"
participant App as "src/App.tsx"
participant Router as "react-router-dom"
participant Providers as "Providers (QueryClient, Auth)"
participant Pages as "Page Components"
Dev->>NPM : Run "dev"
NPM->>Vite : Start dev server (port 5173)
Vite->>TS : Type-check (on demand)
Vite->>Main : Serve entry module
Main->>App : Render <App />
App->>Providers : Wrap with QueryClientProvider, AuthProvider
App->>Router : Configure Routes
Router-->>Pages : Resolve route and render page
Note over App,Pages : Attribution tracker listens to URL search params
```

**Diagram sources**
- [package.json:6-12](file://frontend/package.json#L6-L12)
- [vite.config.ts:13-16](file://frontend/vite.config.ts#L13-L16)
- [main.tsx:1-11](file://frontend/src/main.tsx#L1-L11)
- [App.tsx:35-167](file://frontend/src/App.tsx#L35-L167)

## Detailed Component Analysis

### Vite Configuration
- Plugins: React plugin enables JSX/TSX support.
- Aliases: @ resolves to ./src for imports.
- Dev server: host true, port 5173.
- Test runner: globals enabled, jsdom environment, setup file, CSS disabled, timeout 15s.

```mermaid
flowchart TD
Start(["Vite Config"]) --> Plugins["Enable React Plugin"]
Plugins --> Alias["@ -> ./src"]
Alias --> Server["Dev Server: host=true, port=5173"]
Server --> Test["Test: globals, jsdom, setup, css=false, timeout"]
Test --> End(["Config Ready"])
```

**Diagram sources**
- [vite.config.ts:6-24](file://frontend/vite.config.ts#L6-L24)

**Section sources**
- [vite.config.ts:1-25](file://frontend/vite.config.ts#L1-L25)

### TypeScript Configuration
- Root tsconfig.json references app and node projects and sets baseUrl and path aliases.
- tsconfig.app.json:
  - Target ES2020, lib includes DOM, module ESNext, bundler resolution.
  - JSX react-jsx, strict mode, noEmit (type-check only).
  - Types include vite/client.
- tsconfig.node.json:
  - Targets Node-side config files, composite project.

```mermaid
classDiagram
class TsConfigRoot {
+files : []
+references : ["tsconfig.app.json","tsconfig.node.json"]
+compilerOptions.baseUrl : "."
+compilerOptions.paths["@/*" : "./src/*"]
}
class TsConfigApp {
+target : "ES2020"
+module : "ESNext"
+jsx : "react-jsx"
+strict : true
+noEmit : true
+types : ["vite/client"]
+include : ["src"]
}
class TsConfigNode {
+target : "ES2022"
+module : "ESNext"
+composite : true
+include : ["vite.config.ts"]
}
TsConfigRoot --> TsConfigApp : "references"
TsConfigRoot --> TsConfigNode : "references"
```

**Diagram sources**
- [tsconfig.json:1-14](file://frontend/tsconfig.json#L1-L14)
- [tsconfig.app.json:1-26](file://frontend/tsconfig.app.json#L1-L26)
- [tsconfig.node.json:1-17](file://frontend/tsconfig.node.json#L1-L17)

**Section sources**
- [tsconfig.json:1-14](file://frontend/tsconfig.json#L1-L14)
- [tsconfig.app.json:1-26](file://frontend/tsconfig.app.json#L1-L26)
- [tsconfig.node.json:1-17](file://frontend/tsconfig.node.json#L1-L17)

### Application Bootstrap (main.tsx)
- Creates a React root and renders App inside StrictMode.
- Imports global styles.

```mermaid
flowchart TD
MStart(["main.tsx"]) --> CreateRoot["ReactDOM.createRoot(root)"]
CreateRoot --> Render["Render <App /> under StrictMode"]
Render --> Styles["Import index.css"]
Styles --> MEnd(["App mounted"])
```

**Diagram sources**
- [main.tsx:1-11](file://frontend/src/main.tsx#L1-L11)

**Section sources**
- [main.tsx:1-11](file://frontend/src/main.tsx#L1-L11)

### Application Bootstrap (App.tsx)
- Initializes QueryClient with default options (retry once, no refetch on window focus).
- Wraps app with QueryClientProvider and AuthProvider.
- Sets up BrowserRouter and a set of Routes including public pages, authenticated admin routes, and a catch-all redirect.
- Adds an attribution tracker that reads URL search params and stores attribution info.
- Renders a Toaster for notifications.

```mermaid
flowchart TD
AStart(["App.tsx"]) --> QC["Create QueryClient"]
QC --> Providers["Wrap with QueryClientProvider + AuthProvider"]
Providers --> Router["BrowserRouter + Routes"]
Router --> Public["Public Routes (home, login, register, catalogue, etc.)"]
Router --> Protected["Protected Routes (RequireAuth)"]
Router --> CatchAll["Catch-all -> Navigate('/')"]
Providers --> Tracker["AttributionTracker (useLocation)"]
Providers --> Toast["Toaster"]
Toast --> AEnd(["App ready"])
```

**Diagram sources**
- [App.tsx:35-167](file://frontend/src/App.tsx#L35-L167)

**Section sources**
- [App.tsx:1-167](file://frontend/src/App.tsx#L1-L167)

## Dependency Analysis
- Runtime dependencies include React, React DOM, React Router, TanStack Query, Axios, Radix UI primitives, Tailwind utilities, QR code generation, toast notifications, and styling helpers.
- Development dependencies include Vite, React plugin, TypeScript, PostCSS/Autoprefixer, Tailwind, Vitest, Testing Library, JSDOM, and type definitions.

```mermaid
graph LR
subgraph "Runtime"
R1["react"]
R2["react-dom"]
R3["react-router-dom"]
R4["@tanstack/react-query"]
R5["axios"]
R6["radix-ui/*"]
R7["sonner"]
R8["tailwind-merge"]
R9["lucide-react"]
R10["qrcode.react"]
end
subgraph "Dev"
D1["vite"]
D2["@vitejs/plugin-react"]
D3["typescript"]
D4["vitest"]
D5["postcss"]
D6["autoprefixer"]
D7["tailwindcss"]
D8["@testing-library/*"]
D9["jsdom"]
end
R3 --> R1
R4 --> R1
R6 --> R1
R7 --> R1
R9 --> R1
D2 --> D1
D4 --> D1
```

**Diagram sources**
- [package.json:14-53](file://frontend/package.json#L14-L53)

**Section sources**
- [package.json:14-53](file://frontend/package.json#L14-L53)

## Performance Considerations
- Build pipeline performs a type check before building, ensuring type safety without emitting JS.
- Vite’s dev server provides fast HMR and optimized dependency pre-bundling.
- Production builds are optimized by Vite/Rollup; consider enabling code splitting and lazy loading at the route level if needed.
- QueryClient defaults reduce unnecessary refetches and retries, improving perceived performance.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
- Port conflicts:
  - The dev server is configured to listen on port 5173. If another process uses it, change the port in the Vite config or stop the conflicting process.
- Host binding:
  - host is set to true to allow network access. Ensure your firewall allows inbound connections on the dev port.
- TypeScript errors during build:
  - The build script runs tsc first. Fix reported type errors before running the build again.
- Path alias not resolving:
  - Ensure you import using the @ prefix and that both Vite alias and tsconfig paths are aligned.
- Tests failing due to missing setup:
  - The test runner expects a setup file referenced in the Vite config. Verify the path exists and exports any required globals.
- Environment variables:
  - Access runtime env vars via import.meta.env.* in Vite. For Node-side config, use process.env.

**Section sources**
- [vite.config.ts:13-23](file://frontend/vite.config.ts#L13-L23)
- [package.json:6-12](file://frontend/package.json#L6-L12)

## Conclusion
The frontend is a modern Vite + React + TypeScript application with clear separation between app and Node-side configurations. The bootstrap sequence initializes providers, routing, and UI notifications, while the build and dev tooling provide a smooth developer experience. Use the provided scripts to develop, test, and build, and adjust Vite and TypeScript settings as your project grows.