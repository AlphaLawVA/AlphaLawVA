"use client";

import { useEffect, useState } from "react";
import { LoaderCircle } from "lucide-react";
import styles from "../feature-demo.module.css";

/** 초안 생성 진행 화면. 실제 진행률은 알 수 없어 시간에 따라 92%까지만 채운다. */
export function GeneratingStage({ generationStatus }: { generationStatus: "queued" | "processing" }) {
  const [progress, setProgress] = useState(12);

  useEffect(() => {
    const timer = window.setInterval(
      () => setProgress((value) => Math.min(92, value + 1)),
      900,
    );
    return () => window.clearInterval(timer);
  }, []);

  return (
    <section className={styles.processingCard} aria-live="polite">
      <span><LoaderCircle className={styles.spinner} size={28} aria-hidden="true" /></span>
      <h2>내용증명 초안을 작성하고 있습니다</h2>
      <p>{generationStatus === "queued" ? "생성 요청을 접수하고 있습니다." : "확인된 계약정보와 요청을 정리하고 관련 법령·판례 근거를 연결하고 있습니다."}</p>
      <div className={styles.progressHeader}><span>{generationStatus === "queued" ? "생성 대기" : "문서 구조 및 근거 구성"}</span><strong>{progress}%</strong></div>
      <div className={styles.progressTrack}><i style={{ width: `${progress}%` }} /></div>
    </section>
  );
}
