import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import HomePage from "../app/page";
import ArchivePage from "../components/radio-archive/ArchivePage";
import Wrtc2030Page from "../components/wrtc2030/Wrtc2030Page";
import "../app/globals.css";

const pathname = window.location.pathname;
const isArchive = pathname.startsWith("/projects/mb4x-radio-archive");
const isWrtc2030 = pathname.startsWith("/projects/wrtc2030");

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    {isArchive ? <ArchivePage /> : isWrtc2030 ? <Wrtc2030Page /> : <HomePage />}
  </StrictMode>,
);
