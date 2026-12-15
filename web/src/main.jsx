import React from "react";
import { createRoot } from "react-dom/client";
import { native } from "./native.js";
import App from "./App.jsx";
import "@fontsource-variable/schibsted-grotesk";
import "./styles.css";

createRoot(document.getElementById("root")).render(<App />);
if (!native && "serviceWorker" in navigator && import.meta.env.PROD) navigator.serviceWorker.register("/sw.js").catch(() => {});
