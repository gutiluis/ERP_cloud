/// <reference types="vitest/config" />

// descr: configure development/build tool; not react app

import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

export default defineConfig({
    base: "/erp/static/",
    plugins: [react(), tailwindcss()],
});
