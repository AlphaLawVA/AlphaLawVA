"use client";

import { useEffect, useState } from "react";
import { Check, ScanText } from "lucide-react";
import { LiveProgress } from "@/components/live-progress";
import reviewStyles from "../contract-review/contract-review.module.css";

// 계약서 검토의 OCR 분석 화면과 같은 단계 구성(copy 포함)을 그대로 쓴다.
const ocrStages = [
  { at: 12, label: "업로드한 문서 형식을 확인하고 있습니다" },
  { at: 30, label: "Google Document AI가 글자와 표 영역을 인식하고 있습니다" },
  { at: 85, label: "계약정보를 사용자 확인 항목으로 구조화하고 있습니다" },
  { at: 100, label: "확인 화면을 준비하고 있습니다" },
];

/** 문서 분석 진행 화면. 끝나면 100%를 잠시 보여준 뒤 onDone을 부른다. */
export function ProcessingStage({ finished, isRealOcr, onDone }: {
  /** 실제 OCR 응답이 도착했는지 여부. 샘플 계약서에서는 쓰지 않는다. */
  finished: boolean;
  isRealOcr: boolean;
  onDone: () => void;
}) {
  const [elapsedProgress, setElapsedProgress] = useState(isRealOcr ? 12 : 8);
  const progress = isRealOcr && finished ? 100 : elapsedProgress;

  // 실제 OCR은 응답이 올 때까지 92%에서 기다리고, 샘플은 바로 100%까지 채운다.
  useEffect(() => {
    const [limit, step, interval] = isRealOcr ? [92, 4, 250] : [100, 5, 120];
    const timer = window.setInterval(
      () => setElapsedProgress((value) => Math.min(limit, value + step)),
      interval,
    );
    return () => window.clearInterval(timer);
  }, [isRealOcr]);

  useEffect(() => {
    if (progress < 100) return;
    const timer = window.setTimeout(onDone, 350);
    return () => window.clearTimeout(timer);
  }, [onDone, progress]);

  const currentOcrStageIndex = Math.max(
    0,
    ocrStages.reduce((index, ocrStage, nextIndex) => (progress >= ocrStage.at ? nextIndex : index), 0),
  );

  return (
    <main className={reviewStyles.processingPage}>
      <section className={reviewStyles.processingPanel}>
        <span className={reviewStyles.processingIcon}><ScanText size={30} aria-hidden="true" /></span>
        <p className={reviewStyles.processingEyebrow}>문서 분석 중</p>
        <h1>업로드한 문서를 읽고 있습니다</h1>
        <p>{isRealOcr ? "Google Document AI가 문서를 인식하고 있습니다. 이 화면을 닫거나 새로고침하지 말고 잠시 기다려주세요." : "페이지 수와 글씨 상태에 따라 시간이 조금 더 걸릴 수 있습니다. 이 화면을 닫지 말고 잠시 기다려주세요."}</p>
        <div className={reviewStyles.progressHeader}><span>{ocrStages[currentOcrStageIndex].label}</span><strong>{progress}%</strong></div>
        <div className={`${reviewStyles.progressTrack} ${reviewStyles.progressTrackActive}`}><span style={{ width: `${progress}%` }} /></div>
        <LiveProgress waitingHint="문서 인식에 시간이 걸리고 있습니다. 서버가 처리 중이니 닫지 말고 기다려주세요." />
        <ol className={reviewStyles.processingSteps}>
          {ocrStages.map((ocrStage, index) => {
            const done = progress === 100 || index < currentOcrStageIndex;
            return <li className={done ? reviewStyles.processingDone : ""} key={ocrStage.label}><i>{done ? <Check size={14} /> : index + 1}</i><span>{ocrStage.label}</span></li>;
          })}
        </ol>
      </section>
    </main>
  );
}
