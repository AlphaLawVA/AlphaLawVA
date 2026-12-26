"use client";

import { AlertCircle, CheckCircle2, FileText, ScanText, Upload } from "lucide-react";
import { UploadGuide } from "@/components/upload-guide";
import { validateDemoFile } from "@/lib/demo-validation";
import { clearDocumentPreviews, setDocumentPreview } from "@/lib/document-preview-store";
// 계약서 검토의 OCR 동의 문구와 디자인을 맞추기 위해 같은 스타일시트를 함께 쓴다.
import reviewStyles from "../contract-review/contract-review.module.css";
import styles from "../feature-demo.module.css";

export type ContractUpload = {
  /** 선택한 파일 이름. 비어 있으면 아직 고르지 않은 상태다. */
  fileName: string;
  /** 실제로 올린 파일. 샘플 계약서를 고르면 null이다. */
  file: File | null;
  contractType: "jeonse" | "monthly_rent" | "sale";
  providerConsent: boolean;
  error: string;
};

export const emptyUpload: ContractUpload = {
  fileName: "",
  file: null,
  contractType: "jeonse",
  providerConsent: false,
  error: "",
};

export function UploadStage({ onChange, onStart, upload }: {
  onChange: (upload: ContractUpload) => void;
  onStart: () => void;
  upload: ContractUpload;
}) {
  const { contractType, error, file, fileName, providerConsent } = upload;

  function selectFile(selected?: File) {
    if (!selected) return;
    const validationError = validateDemoFile(selected)
      || (selected.name.split(".").pop()?.toLowerCase() !== "pdf"
        ? "현재 실시간 OCR은 3페이지 표준 계약서 PDF만 지원합니다."
        : "");
    onChange({
      ...upload,
      fileName: validationError ? "" : selected.name,
      file: validationError ? null : selected,
      providerConsent: false,
      error: validationError,
    });
    if (!validationError) {
      clearDocumentPreviews();
      setDocumentPreview("contract", selected);
    }
  }

  function selectSample() {
    clearDocumentPreviews();
    onChange({
      ...upload,
      fileName: "전세_손글씨_샘플.pdf",
      file: null,
      providerConsent: false,
      error: "",
    });
  }

  return (
    <div className={styles.split}>
      <section className={styles.panel}>
        <h2>계약서를 올려주세요</h2>
        <p className={styles.panelLead}>내용증명의 당사자, 목적물, 금액과 계약기간을 확인하는 데 사용합니다.</p>
        <div className={styles.letterDropzone}>
          <span><Upload size={24} /></span><strong>PDF 또는 이미지 파일</strong><p>PDF, JPG, PNG · 최대 20MB</p>
          <label className={styles.secondaryButton}><Upload size={17} />내 파일 선택<input className={styles.fileInput} type="file" accept=".pdf,.jpg,.jpeg,.png" onChange={(event) => selectFile(event.target.files?.[0])} /></label>
          <button className={styles.textButton} type="button" onClick={selectSample}><FileText size={16} />샘플 계약서 사용</button>
        </div>
        {error && <div className={styles.validationNotice} role="alert"><AlertCircle size={19} /><div><strong>파일을 읽을 수 없습니다</strong><span>{error}</span></div></div>}
        {fileName && <div className={styles.uploadedFile}><div><FileText size={17} /><span>{fileName}</span></div><CheckCircle2 size={18} /></div>}
        {file && (
          <>
            <div className={styles.field}>
              <label htmlFor="contract-type">계약 유형</label>
              <select id="contract-type" value={contractType} onChange={(event) => onChange({ ...upload, contractType: event.target.value as ContractUpload["contractType"] })}>
                <option value="jeonse">전세</option>
                <option value="monthly_rent">월세</option>
                <option value="sale">매매</option>
              </select>
            </div>
            <label className={reviewStyles.consentRow}>
              <input checked={providerConsent} type="checkbox" onChange={(event) => onChange({ ...upload, providerConsent: event.target.checked })} />
              <span className={reviewStyles.consentCopy}>
                <strong>Google Document AI 전송에 동의합니다</strong>
                <span>OCR을 위해 선택한 계약서 PDF가 Google LLC의 미국 us 리전으로 전송됩니다.</span>
                <small>서버는 원본 파일과 OCR 원문을 처리 후 저장하지 않습니다. 동의하지 않으면 실시간 OCR을 사용할 수 없습니다.</small>
              </span>
            </label>
          </>
        )}
        <div className={styles.actions}><button className={styles.primaryButton} type="button" disabled={!fileName || (file !== null && !providerConsent)} onClick={onStart}><ScanText size={17} />계약정보 읽기</button></div>
      </section>
      <UploadGuide purpose="letter" />
    </div>
  );
}
