"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { createContractOcrDraft, mapContractOcrDraftToSnapshot } from "@/lib/contract-ocr-api";
import {
  buildCertifiedLetterContract,
  createCertifiedLetterDraft,
  waitForCertifiedLetterDraft,
} from "@/lib/certified-letter-api";
import { certifiedLetterContractSnapshot } from "@/lib/certified-letter-data";
import type { ConfirmedContractSnapshot } from "@/lib/demo-types";
import { clearDocumentPreviews } from "@/lib/document-preview-store";
import { isAbortError } from "@/lib/job-polling";
import { VerifySnapshotDemo } from "../contract-review/verify/verify-snapshot-demo";
import styles from "../feature-demo.module.css";
import { GeneratingStage } from "./generating-stage";
import { ProcessingStage } from "./processing-stage";
import { RequestStage, emptyLetterRequest, findRequestError } from "./request-stage";
import { ResultStage, type GeneratedLetter } from "./result-stage";
import { UploadStage, emptyUpload } from "./upload-stage";

type Stage = "upload" | "processing" | "verify" | "request" | "generating" | "result";

// 화면은 단계별 파일이 그리고, 여기서는 단계 이동과 단계 사이에 넘길 값만 맡는다.
export default function CertifiedLetterPage() {
  const [stage, setStage] = useState<Stage>("upload");
  const [upload, setUpload] = useState(emptyUpload);
  const [isRealOcr, setIsRealOcr] = useState(false);
  const [ocrFinished, setOcrFinished] = useState(false);
  const [confirmedSnapshot, setConfirmedSnapshot] = useState<ConfirmedContractSnapshot>(certifiedLetterContractSnapshot);
  const [form, setForm] = useState(emptyLetterRequest);
  const [error, setError] = useState("");
  const [generationStatus, setGenerationStatus] = useState<"queued" | "processing">("queued");
  const [letter, setLetter] = useState<GeneratedLetter | null>(null);
  const generationAbort = useRef<AbortController | null>(null);
  const showVerify = useCallback(() => setStage("verify"), []);

  // 화면을 떠나면 생성 결과를 더 기다리지 않는다.
  useEffect(() => () => generationAbort.current?.abort(), []);

  async function startReading() {
    setUpload({ ...upload, error: "" });
    setOcrFinished(false);
    setIsRealOcr(upload.file !== null);
    setStage("processing");
    if (!upload.file) return;
    try {
      const draft = await createContractOcrDraft(upload.file, upload.contractType);
      setConfirmedSnapshot(mapContractOcrDraftToSnapshot(draft));
      setOcrFinished(true);
    } catch (ocrError) {
      setUpload({
        ...upload,
        error: ocrError instanceof Error ? ocrError.message : "계약정보를 읽지 못했습니다.",
      });
      setIsRealOcr(false);
      setStage("upload");
    }
  }

  async function generateLetter() {
    const requestError = findRequestError(form);
    if (requestError) {
      setError(requestError);
      return;
    }
    const controller = new AbortController();
    generationAbort.current = controller;
    try {
      const contract = buildCertifiedLetterContract(confirmedSnapshot);
      setError("");
      setGenerationStatus("queued");
      setStage("generating");
      const accepted = await createCertifiedLetterDraft(
        {
          sender_role: form.senderRole,
          purpose: form.purpose.trim(),
          facts: form.facts.trim(),
          requested_deadline: form.deadlineMode === "date" ? form.requestedDeadline : null,
          contract,
        },
        crypto.randomUUID(),
      );
      const job = await waitForCertifiedLetterDraft(accepted.draft_id, {
        signal: controller.signal,
        onStatus: (status) => {
          if (status === "queued" || status === "processing") setGenerationStatus(status);
        },
      });
      if (job.outcome !== "draft_ready" || !job.result) {
        const missing = job.missing_information.length > 0
          ? ` 필요한 정보: ${job.missing_information.join(", ")}`
          : "";
        throw new Error(`${job.message ?? "내용증명 초안을 생성하지 못했습니다."}${missing}`);
      }
      setLetter({ draftId: job.draft_id, generatedAt: new Date(), result: job.result });
      setStage("result");
    } catch (generationError) {
      if (isAbortError(generationError)) return;
      setError(generationError instanceof Error ? generationError.message : "내용증명 생성을 요청하지 못했습니다.");
      setStage("request");
    }
  }

  function restart() {
    clearDocumentPreviews();
    setUpload(emptyUpload);
    setIsRealOcr(false);
    setConfirmedSnapshot(certifiedLetterContractSnapshot);
    setForm(emptyLetterRequest);
    setError("");
    setLetter(null);
    setStage("upload");
  }

  // 계약서 검토의 문서 분석 화면처럼 헤더와 단계 표시 없이 전체 화면으로 보여준다.
  if (stage === "processing") {
    return <ProcessingStage finished={ocrFinished} isRealOcr={isRealOcr} onDone={showVerify} />;
  }

  const stepIndex = stage === "upload" ? 0 : stage === "verify" ? 1 : stage === "request" ? 2 : 3;

  return (
    <main className={stage === "verify" ? `${styles.page} ${styles.pageWide}` : styles.page}>
      <header className={styles.header}>
        <p className={styles.eyebrow}>계약정보를 바탕으로 전달 내용을 문서화</p>
        <h1>내용증명 생성</h1>
        <p>계약서에서 핵심 정보를 확인한 뒤, 상대방에게 전달할 요구를 내용증명 초안으로 정리합니다.</p>
      </header>
      <div className={styles.steps} aria-label="내용증명 생성 단계">
        {["계약서 업로드", "정보 확인", "요청 입력", "생성 결과"].map((label, index) => <span className={stepIndex === index ? styles.activeStep : ""} key={label}>{String(index + 1).padStart(2, "0")} {label}</span>)}
      </div>

      {stage === "upload" && <UploadStage onChange={setUpload} onStart={() => void startReading()} upload={upload} />}

      {stage === "verify" && (
        <VerifySnapshotDemo
          allowedContractTypes={["전세", "월세", "매매"]}
          initialContractSnapshot={confirmedSnapshot}
          lockContractType={isRealOcr}
          modeOverride="contract"
          onBack={() => { setIsRealOcr(false); setStage("upload"); }}
          onComplete={(snapshot) => {
            setConfirmedSnapshot(snapshot);
            setForm({ ...form, senderRole: snapshot.contractType === "매매" ? "buyer" : "lessee" });
            setStage("request");
          }}
          submitLabel="요청 입력으로"
        />
      )}

      {stage === "request" && (
        <RequestStage
          contractType={confirmedSnapshot.contractType}
          error={error}
          form={form}
          onBack={() => setStage("verify")}
          onChange={setForm}
          onClearError={() => setError("")}
          onSubmit={() => void generateLetter()}
        />
      )}

      {stage === "generating" && <GeneratingStage generationStatus={generationStatus} />}

      {stage === "result" && letter && <ResultStage letter={letter} onRestart={restart} />}
    </main>
  );
}
