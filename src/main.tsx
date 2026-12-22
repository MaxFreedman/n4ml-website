import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import HomePage from "../app/page";
import ArchivePage from "../components/radio-archive/ArchivePage";
import Wrtc2030Page from "../components/wrtc2030/Wrtc2030Page";
import ForecastPaper from "../components/whitepapers/ForecastPaper";
import "../app/globals.css";

const pathname = window.location.pathname;
const isArchive = pathname.startsWith("/projects/mb4x-radio-archive");
const isWrtc2030 = pathname.startsWith("/projects/wrtc2030");
const isPaper = pathname.startsWith("/whitepapers/wrtc-2030-forecast");

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    {isArchive ? <ArchivePage /> : isWrtc2030 ? <Wrtc2030Page /> : isPaper ? <ForecastPaper /> : <HomePage />}
  </StrictMode>,
);
