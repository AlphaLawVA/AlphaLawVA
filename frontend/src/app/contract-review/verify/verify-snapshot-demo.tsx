"use client";

import Link from "next/link";
import { useEffect, useMemo, useRef, useState, useSyncExternalStore } from "react";
import { AlertCircle, AlertTriangle, Check, CheckCircle2, ChevronDown, FileSearch, MapPin, ScanText, ShieldCheck } from "lucide-react";
import { DemoDocument } from "@/components/demo-document";
import { confirmedContractSnapshot, confirmedRegistrySnapshot, contractSnapshots } from "@/lib/mock-data";
import { createContractReview } from "@/lib/contract-api";
import { isAbortError } from "@/lib/job-polling";
import { saveContractReviewResult } from "@/lib/contract-review-session";
import {
  clearContractOcrDraft,
  getContractOcrDraftVersion,
  loadContractOcrDraft,
  loadRegistryOcrDraft,
  subscribeContractOcrDraft,
} from "@/lib/contract-ocr-session";
import { clearDocumentPreviews } from "@/lib/document-preview-store";
import type { ConfirmedContractSnapshot, ConfirmedRegistrySnapshot, DocumentMode, FieldStatus, SnapshotField } from "@/lib/demo-types";
import { useRouter, useSearchParams } from "next/navigation";
import { LiveProgress } from "@/components/live-progress";
import styles from "../contract-review.module.css";

type VerifyTab = "contract" | "registry";

// 서버 처리 단계(precheck, retrieve, analyze, validate, repair)를 진행 화면의 단계 임계값(12/38/68/92)에 맞춘다.
const REVIEW_STAGE_PROGRESS: Record<string, number> = {
  precheck: 12,
  retrieve: 38,
  analyze: 68,
  validate: 92,
  repair: 92,
};

type VerifySnapshotDemoProps = {
  initialContractSnapshot?: ConfirmedContractSnapshot;
  allowedContractTypes?: ConfirmedContractSnapshot["contractType"][];
  modeOverride?: DocumentMode;
  // 실시간 OCR로 이미 유형이 확정된 경우 전환을 잠근다. URL의 source=ocr로 판단하지
  // 않는 호출부(예: 내용증명 생성)를 위해 명시적으로 지정할 수 있게 둔다.
  lockContractType?: boolean;
  onBack?: () => void;
  onComplete?: (contractSnapshot: ConfirmedContractSnapshot) => void;
  submitLabel?: string;
};

const STATUS_LABEL: Record<FieldStatus, string> = {
  automatic: "자동 인식됨",
  "needs-confirmation": "확인 필요",
  "user-confirmed": "사용자 확인",
  "user-modified": "사용자 수정",
  "confirmed-empty": "확인된 빈값",
};

function readMode(value: string | null): DocumentMode {
  return value === "contract" || value === "registry" ? value : "both";
}

function isPending(field: SnapshotField) {
  return field.status === "needs-confirmation";
}

function copyContractSnapshot(): ConfirmedContractSnapshot {
  return { ...confirmedContractSnapshot, fields: confirmedContractSnapshot.fields.map((field) => ({ ...field, source: { ...field.source } })) };
}

function copyRegistrySnapshot(): ConfirmedRegistrySnapshot {
  return { ...confirmedRegistrySnapshot, fields: confirmedRegistrySnapshot.fields.map((field) => ({ ...field, source: { ...field.source } })), rights: confirmedRegistrySnapshot.rights.map((right) => ({ ...right, source: { ...right.source } })) };
}

// 화면 상태가 보존되므로, 새 OCR 결과가 저장되면 key를 바꿔 확인 화면을 새로 만든다.
export function VerifySnapshotDemo(props: VerifySnapshotDemoProps) {
  const draftVersion = useSyncExternalStore(subscribeContractOcrDraft, getContractOcrDraftVersion, () => 0);
  return <VerifySnapshotContent key={draftVersion} {...props} />;
}

function VerifySnapshotContent({ allowedContractTypes, initialContractSnapshot, lockContractType, modeOverride, onBack, onComplete, submitLabel }: VerifySnapshotDemoProps) {
  const router = useRouter();
  const searchParams = useSearchParams();
  const mode = modeOverride ?? readMode(searchParams.get("documents"));
  const isOcrSource = searchParams.get("source") === "ocr";
  const typeLocked = lockContractType ?? isOcrSource;
  const [tab, setTab] = useState<VerifyTab>(mode === "registry" ? "registry" : "contract");
  const [missingOcrDraft] = useState(() => (
    isOcrSource
    && !initialContractSnapshot
    && (!loadContractOcrDraft() || (mode === "both" && !loadRegistryOcrDraft()))
  ));
  const [contractSnapshot, setContractSnapshot] = useState(() => {
    const ocrDraft = isOcrSource ? loadContractOcrDraft() : null;
    const initial = initialContractSnapshot ?? ocrDraft;
    return initial
      ? { ...initial, fields: initial.fields.map((field) => ({ ...field, source: { ...field.source } })) }
      : copyContractSnapshot();
  });
  const [registrySnapshot, setRegistrySnapshot] = useState(() => {
    const ocrDraft = isOcrSource && mode === "both" ? loadRegistryOcrDraft() : null;
    return ocrDraft
      ? {
          fields: ocrDraft.fields.map((field) => ({ ...field, source: { ...field.source } })),
          rights: ocrDraft.rights.map((right) => ({ ...right, source: { ...right.source } })),
        }
      : copyRegistrySnapshot();
  });
  const [contractConfirmed, setContractConfirmed] = useState(false);
  const [registryConfirmed, setRegistryConfirmed] = useState(false);
  const [confirmedRightIds, setConfirmedRightIds] = useState<string[]>([]);
  const [showAutomatic, setShowAutomatic] = useState(false);
  const [activeAnchor, setActiveAnchor] = useState("contract-date");
  const [submissionError, setSubmissionError] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [reviewProgress, setReviewProgress] = useState(12);
  const snapshot = tab === "contract" ? contractSnapshot : registrySnapshot;
  const fields = snapshot.fields;
  const pendingFields = fields.filter(isPending);
  const pendingRights = tab === "registry" ? registrySnapshot.rights.filter((right) => right.status !== "cancelled" && !confirmedRightIds.includes(right.id)) : [];
  const documentReady = pendingFields.length === 0 && pendingRights.length === 0;
  const currentConfirmed = tab === "contract" ? contractConfirmed : registryConfirmed;
  const setCurrentConfirmed = tab === "contract" ? setContractConfirmed : setRegistryConfirmed;
  const contractReady = !contractSnapshot.fields.some(isPending) && contractConfirmed;
  const registryReady = !registrySnapshot.fields.some(isPending) && registrySnapshot.rights.filter((right) => right.status !== "cancelled").every((right) => confirmedRightIds.includes(right.id)) && registryConfirmed;
  const canSubmit = mode === "both" ? contractReady && registryReady : tab === "contract" ? contractReady : registryReady;
  const priorityFields = fields.filter((field) => field.priority !== "automatic");
  const automaticFields = fields.filter((field) => field.priority === "automatic");
  const groupedPriorityFields = useMemo(() => groupFields(priorityFields), [priorityFields]);
  const groupedAutomaticFields = useMemo(() => groupFields(automaticFields), [automaticFields]);

  // 화면을 떠나면 진행 중인 폴링을 멈추고, 뒤로 왔을 때 검토 중 화면에 머물지 않게 한다.
  const reviewAbort = useRef<AbortController | null>(null);
  useEffect(() => () => {
    reviewAbort.current?.abort();
    setIsSubmitting(false);
  }, []);

  if (missingOcrDraft) {
    return <section className={styles.panel}><div className={styles.validationBanner} role="alert"><AlertCircle size={19} /><div><strong>OCR 확인 정보를 찾을 수 없습니다</strong><span>이전 결과 대신 업로드한 문서를 다시 인식해야 합니다.</span></div></div><div className={styles.actions}><Link className={styles.primaryButton} href="/contract-review">문서 다시 선택</Link></div></section>;
  }

  if (isSubmitting) {
    const stages = [
      { at: 12, label: "확정한 계약정보를 검증하고 있습니다" },
      { at: 38, label: "관련 법령과 판례 근거를 찾고 있습니다" },
      { at: 68, label: "근거를 바탕으로 특약을 검토하고 있습니다" },
      { at: 92, label: "검토 결과 화면을 구성하고 있습니다" },
    ];
    const currentIndex = stages.reduce((index, stage, nextIndex) => reviewProgress >= stage.at ? nextIndex : index, 0);
    return <main className={styles.processingPage}><section className={styles.processingPanel}><span className={styles.processingIcon}><ScanText size={30} aria-hidden="true" /></span><p className={styles.processingEyebrow}>계약서 검토 중</p><h1>확인한 계약정보를 검토하고 있습니다</h1><p>법령·판례 검색과 AI 검토가 끝날 때까지 이 화면을 닫거나 새로고침하지 마세요.</p><div className={styles.progressHeader}><span>{stages[currentIndex].label}</span><strong>{reviewProgress}%</strong></div><div className={`${styles.progressTrack} ${styles.progressTrackActive}`}><span style={{ width: `${reviewProgress}%` }} /></div><LiveProgress waitingHint="법령 근거를 찾고 검토문을 만드는 데 시간이 걸리고 있습니다. 서버가 처리 중이니 닫지 말고 기다려주세요." /><ol className={styles.processingSteps}>{stages.map((stage, index) => { const done = index < currentIndex; return <li className={done ? styles.processingDone : ""} key={stage.label}><i>{done ? <Check size={14} /> : index + 1}</i><span>{stage.label}</span></li>; })}</ol></section></main>;
  }

  function updateField(id: string, value: string) {
    const update = (field: SnapshotField) => field.id === id ? { ...field, value, status: value.trim() ? "user-modified" as const : "needs-confirmation" as const } : field;
    if (tab === "contract") {
      setContractSnapshot((current) => ({ ...current, fields: current.fields.map(update) }));
    } else {
      setRegistrySnapshot((current) => ({ ...current, fields: current.fields.map(update) }));
    }
    setCurrentConfirmed(false);
    setActiveAnchor(id);
  }

  function confirmField(id: string) {
    const confirm = (field: SnapshotField) => field.id === id ? { ...field, status: field.value.trim() ? "user-confirmed" as const : "confirmed-empty" as const } : field;
    if (tab === "contract") {
      setContractSnapshot((current) => ({ ...current, fields: current.fields.map(confirm) }));
    } else {
      setRegistrySnapshot((current) => ({ ...current, fields: current.fields.map(confirm) }));
    }
    setCurrentConfirmed(false);
  }

  function confirmAllFields() {
    const confirm = (field: SnapshotField) => ({
      ...field,
      status: field.value.trim() ? "user-confirmed" as const : "confirmed-empty" as const,
    });
    if (tab === "contract") {
      setContractSnapshot((current) => ({ ...current, fields: current.fields.map(confirm) }));
    } else {
      setRegistrySnapshot((current) => ({ ...current, fields: current.fields.map(confirm) }));
      setConfirmedRightIds((current) => Array.from(new Set([
        ...current,
        ...registrySnapshot.rights.filter((right) => right.status !== "cancelled").map((right) => right.id),
      ])));
    }
    setCurrentConfirmed(false);
  }

  function selectSource(label: string) {
    const matched = fields.find((field) => field.source.label === label);
    if (matched) setActiveAnchor(matched.id);
  }

  function toggleRight(id: string) {
    setConfirmedRightIds((current) => current.includes(id) ? current.filter((rightId) => rightId !== id) : [...current, id]);
    setRegistryConfirmed(false);
  }

  function changeContractType(contractType: ConfirmedContractSnapshot["contractType"]) {
    if (typeLocked) return;
    const next = contractSnapshots[contractType];
    setContractSnapshot({ ...next, fields: next.fields.map((field) => ({ ...field, source: { ...field.source } })) });
    setContractConfirmed(false);
    setActiveAnchor("contract-type");
  }

  async function completeVerification() {
    if (onComplete) {
      onComplete(contractSnapshot);
      return;
    }
    if (mode === "registry") {
      setSubmissionError("현재 등본 단독 검토 API는 준비되지 않았습니다. 계약서와 함께 검토해주세요.");
      return;
    }
    setSubmissionError("");
    setReviewProgress(12);
    setIsSubmitting(true);
    reviewAbort.current?.abort();
    const controller = new AbortController();
    reviewAbort.current = controller;
    try {
      const result = await createContractReview(
        contractSnapshot,
        mode === "both" ? registrySnapshot : null,
        {
          signal: controller.signal,
          // 서버가 알려 주는 처리 단계에 맞춰 진행도를 올린다(뒤로 가지 않는다).
          onUpdate: (snapshot) => {
            const next = snapshot.stage ? REVIEW_STAGE_PROGRESS[snapshot.stage] : undefined;
            if (next) setReviewProgress((value) => Math.max(value, next));
          },
        },
      );
      if (controller.signal.aborted) return;
      saveContractReviewResult(result);
      clearContractOcrDraft();
      clearDocumentPreviews();
      router.push(`/contract-review/result?documents=${mode}`);
    } catch (error) {
      if (isAbortError(error)) return;
      setSubmissionError(
        error instanceof Error ? error.message : "계약서 검토 요청을 처리하지 못했습니다.",
      );
      // 성공하면 결과 화면이 뜰 때까지 검토 중 화면을 유지하고, 실패했을 때만 확인 화면으로 돌아간다.
      setIsSubmitting(false);
    }
  }

  return <>
    <div className={styles.warningBanner}><AlertTriangle size={20} aria-hidden="true" /><span>OCR 인식값은 원문 대조를 돕기 위한 값입니다. 좌표·신뢰도는 검토 과정에만 사용하며, 계약서 검토 입력에는 확인된 정보만 전달됩니다.</span></div>
    {mode === "both" && <div className={styles.verifyTabs} role="tablist" aria-label="확인할 문서"><button className={tab === "contract" ? styles.verifyTabActive : ""} type="button" onClick={() => setTab("contract")}>계약서 정보 {contractConfirmed && <CheckCircle2 size={16} aria-label="확인 완료" />}</button><button className={tab === "registry" ? styles.verifyTabActive : ""} type="button" onClick={() => setTab("registry")}>등본 정보 {registryConfirmed && <CheckCircle2 size={16} aria-label="확인 완료" />}</button></div>}
    <div className={styles.verifyLayout}>
      <aside className={styles.documentPreview} aria-label="업로드 문서 미리보기"><div className={styles.previewHeading}><FileSearch size={17} /><span>원문 PDF · 1 / 2페이지</span></div><DemoDocument activeAnchor={activeAnchor} kind={tab} onSelectAnchor={selectSource} /></aside>
      <section className={styles.formPanel}>
        <div className={styles.formHeading}><span>{tab === "contract" ? "ConfirmedContractSnapshot" : "ConfirmedRegistrySnapshot"}</span><h2>확인할 정보부터 원문과 대조하세요</h2><p>{tab === "contract" ? "주소·당사자·금액·날짜·특약은 확인된 값만 계약서 검토에 사용합니다." : "현재 소유자와 유효한 권리부담을 먼저 확인하고, 말소 이력은 보조 정보로 확인합니다."}</p>{tab === "contract" && <div className={styles.contractTypeSwitch} role="group" aria-label="계약 유형"><span>계약 유형</span>{(typeLocked ? [contractSnapshot.contractType] : allowedContractTypes ?? ["전세", "월세", "매매"]).map((contractType) => <button className={contractSnapshot.contractType === contractType ? styles.contractTypeActive : ""} disabled={typeLocked} key={contractType} type="button" onClick={() => changeContractType(contractType)}>{contractType}</button>)}</div>}</div>
        <div className={styles.confirmationSummary}><div><strong>확인 필요 {pendingFields.length + pendingRights.length}건</strong><span>원문과 비교한 뒤 개별 항목을 확인 처리해주세요.</span></div><MapPin size={20} aria-hidden="true" /></div>
        {mode === "both" && <ComparisonSummary contract={contractSnapshot} registry={registrySnapshot} />}
        <div className={styles.snapshotGroups}>
          {Object.entries(groupedPriorityFields).map(([group, groupFields]) => <section className={styles.snapshotGroup} key={group}><h3>{group}</h3><div className={styles.snapshotFieldList}>{groupFields.map((field) => <SnapshotFieldRow active={activeAnchor === field.id} field={field} key={field.id} onConfirm={confirmField} onFocus={setActiveAnchor} onUpdate={updateField} />)}</div></section>)}
          {tab === "registry" && <RegistryRights confirmedIds={confirmedRightIds} onConfirm={toggleRight} rights={registrySnapshot.rights} />}
          <details className={styles.automaticDisclosure} open={showAutomatic} onToggle={(event) => setShowAutomatic(event.currentTarget.open)}><summary><ChevronDown size={17} />자동 인식된 보조 정보 {automaticFields.length}건</summary><p>형식 검증을 통과한 일반 필드입니다. 필요할 때만 펼쳐 원문과 비교하세요.</p>{Object.entries(groupedAutomaticFields).map(([group, groupFields]) => <section className={styles.snapshotGroup} key={group}><h3>{group}</h3><div className={styles.snapshotFieldList}>{groupFields.map((field) => <SnapshotFieldRow active={activeAnchor === field.id} field={field} key={field.id} onConfirm={confirmField} onFocus={setActiveAnchor} onUpdate={updateField} />)}</div></section>)}</details>
        </div>
        {!documentReady && <div className={styles.validationBanner} role="alert"><AlertCircle size={19} /><div><strong>아직 확인할 항목이 있습니다</strong><span>{pendingFields.length + pendingRights.length}건을 원문과 대조해 확인 또는 수정한 뒤 제출할 수 있습니다.</span></div></div>}
        {submissionError && <div className={styles.validationBanner} role="alert"><AlertCircle size={19} /><div><strong>검토 요청을 처리하지 못했습니다</strong><span>{submissionError}</span></div></div>}
        <button className={styles.confirmAllButton} disabled={documentReady} type="button" onClick={confirmAllFields}>원문과 일치함 전체 확인</button>
        <div className={styles.checkRow}><label><input type="checkbox" checked={currentConfirmed} disabled={!documentReady} onChange={(event) => setCurrentConfirmed(event.target.checked)} /><span>{tab === "contract" ? "개별 확인을 마쳤으며, 이 계약서 정보를 검토 입력으로 확정합니다." : "개별 확인을 마쳤으며, 이 등본 정보를 검토 입력으로 확정합니다."}</span></label></div>
        {documentReady && !currentConfirmed && <p className={styles.confirmGuide}>모든 항목 확인이 끝났습니다. 위 확인란을 선택하면 검토 결과로 넘어갈 수 있습니다.</p>}
        {mode === "both" && !canSubmit && <p className={styles.confirmGuide}>계약서와 등본의 개별 확인 및 최종 확인을 모두 마쳐야 검토 결과를 볼 수 있습니다.</p>}
        <div className={styles.actions}>{onBack ? <button className={styles.secondaryButton} type="button" onClick={onBack}>문서 다시 선택</button> : <Link className={styles.secondaryButton} href="/contract-review">문서 다시 선택</Link>}{mode === "both" && tab === "contract" && !registryConfirmed ? <button className={styles.primaryButton} disabled={!contractReady || isSubmitting} type="button" onClick={() => setTab("registry")}>등본 정보 확인</button> : <button className={styles.primaryButton} disabled={!canSubmit || isSubmitting} type="button" onClick={completeVerification}>{isSubmitting ? "검토 결과를 준비하고 있습니다" : submitLabel ?? "검토 결과 보기"}</button>}</div>
      </section>
    </div>
  </>;
}

function groupFields(fields: SnapshotField[]) {
  return fields.reduce<Record<string, SnapshotField[]>>((groups, field) => { (groups[field.group] ??= []).push(field); return groups; }, {});
}

function SnapshotFieldRow({ active, field, onConfirm, onFocus, onUpdate }: { active: boolean; field: SnapshotField; onConfirm: (id: string) => void; onFocus: (id: string) => void; onUpdate: (id: string, value: string) => void; }) {
  const pending = isPending(field);
  const className = `status${field.status.replace(/-([a-z])/g, (_, character: string) => character.toUpperCase())}`;
  const confirmed = ["user-confirmed", "user-modified", "confirmed-empty"].includes(field.status);
  return <article className={`${styles.snapshotField} ${active ? styles.snapshotFieldActive : ""} ${pending ? styles.snapshotFieldNeeds : ""}`}><div className={styles.snapshotFieldHeader}><label htmlFor={field.id}>{field.label}</label><div><span className={`${styles.fieldStatus} ${styles[className]}`}>{confirmed && <CheckCircle2 size={13} aria-hidden="true" />}{STATUS_LABEL[field.status]}</span></div></div>{field.multiline ? <textarea id={field.id} onFocus={() => onFocus(field.id)} onChange={(event) => onUpdate(field.id, event.target.value)} value={field.value} /> : <input id={field.id} placeholder={/date/.test(field.id) ? "예: 2026.10.05" : undefined} onFocus={() => onFocus(field.id)} onChange={(event) => onUpdate(field.id, event.target.value)} value={field.value} />}{pending && <button className={styles.confirmFieldButton} type="button" onClick={() => onConfirm(field.id)}>{field.value.trim() ? "원문과 일치함" : "빈값으로 확인"}</button>}</article>;
}

function RegistryRights({ confirmedIds, onConfirm, rights }: { confirmedIds: string[]; onConfirm: (id: string) => void; rights: ConfirmedRegistrySnapshot["rights"]; }) {
  return <section className={styles.snapshotGroup}><h3>권리부담 목록</h3><div className={styles.rightsSections}>{(["갑구", "을구"] as const).map((section) => <div key={section}><h4>{section} · {section === "갑구" ? "소유권에 관한 사항" : "소유권 이외의 권리"}</h4>{rights.filter((right) => right.section === section).map((right) => { const pending = right.status !== "cancelled" && !confirmedIds.includes(right.id); return <article className={`${styles.rightCard} ${right.status === "cancelled" ? styles.rightCancelled : right.status === "active" ? styles.rightActive : styles.rightUnclear}`} key={right.id}><div className={styles.rightCardHeader}><strong>{right.rank}순위{right.rank.includes("-") ? "(부기)" : ""} · {right.purpose}</strong><span>{right.status === "active" ? "유효" : right.status === "cancelled" ? "말소" : "불명"}</span></div><dl>{right.receivedDate && <div><dt>접수일</dt><dd>{right.receivedDate}</dd></div>}{right.holder && <div><dt>권리자</dt><dd>{right.holder}</dd></div>}{right.debtor && <div><dt>채무자</dt><dd>{right.debtor}</dd></div>}{right.maximumAmount && <div><dt>채권최고액</dt><dd>{right.maximumAmount}</dd></div>}</dl><div className={styles.rightActions}>{pending && <button className={styles.confirmFieldButton} type="button" onClick={() => onConfirm(right.id)}>권리부담 확인</button>}{!pending && right.status !== "cancelled" && <span className={styles.rightConfirmed}><CheckCircle2 size={15} />확인됨</span>}</div></article>; })}</div>)}</div></section>;
}

type ComparisonLine = { ok: boolean; text: string };

function fieldText(snapshot: { fields: SnapshotField[] }, id: string) {
  return snapshot.fields.find((field) => field.id === id)?.value.trim() ?? "";
}

function normalizeForComparison(value: string) {
  return value.replace(/\s+/g, "").replace(/[()·,.\-]/g, "");
}

// 화면에 입력된 값으로 계산한 비교 결과. 최종 판단은 검토 결과 단계에서 다시 이루어진다.
function compareDocuments(contract: ConfirmedContractSnapshot, registry: ConfirmedRegistrySnapshot): ComparisonLine[] {
  const contractAddress = normalizeForComparison(fieldText(contract, "property-address"));
  const registryAddress = normalizeForComparison(fieldText(registry, "registry-address"));
  const addressLine: ComparisonLine = !contractAddress || !registryAddress
    ? { ok: false, text: "계약서 주소와 등본 주소를 비교하려면 두 주소를 모두 입력해주세요." }
    : contractAddress.includes(registryAddress) || registryAddress.includes(contractAddress)
      ? { ok: true, text: "계약서 주소와 등본 주소가 일치합니다." }
      : { ok: false, text: "계약서 주소와 등본 주소가 달라 보입니다. 표기 차이인지 원문을 확인해주세요." };

  const lessor = fieldText(contract, "lessor");
  const owner = fieldText(registry, "owner-name");
  const ownerLine: ComparisonLine = !lessor || !owner || /[*]/.test(owner)
    ? { ok: false, text: "임대인과 현재 소유자를 비교할 수 없습니다. 이름이 가려졌거나 비어 있습니다." }
    : normalizeForComparison(owner).includes(normalizeForComparison(lessor))
      ? { ok: true, text: "계약서 임대인과 현재 소유자가 일치합니다." }
      : { ok: false, text: "계약서 임대인과 현재 소유자가 다릅니다. 대리인 계약이면 위임 관계를 확인해주세요." };

  const activeRights = registry.rights.filter((right) => right.status !== "cancelled");
  // 4-1처럼 하이픈이 있는 순위번호는 본 등기의 변경·말소 부기이므로 따로 센다.
  const mainRights = activeRights.filter((right) => !right.rank.includes("-"));
  const noteRights = activeRights.length - mainRights.length;
  const rightsLine: ComparisonLine = activeRights.length === 0
    ? { ok: true, text: "등본에서 확인된 권리 설정이 없습니다." }
    : {
        ok: false,
        text: `등본에서 권리 설정 ${mainRights.length}건${noteRights ? `(변경·말소 부기 ${noteRights}건 별도)` : ""}이 확인됩니다. 말소 여부를 원문에서 확인해주세요.`,
      };

  const hasRestriction = /근저당|저당|담보|권리|설정/.test(fieldText(contract, "special-terms"));
  const termsLine: ComparisonLine = hasRestriction
    ? { ok: true, text: "권리 설정 제한 특약 문구가 확인됩니다." }
    : { ok: false, text: "권리 설정을 제한하는 특약 문구가 확인되지 않습니다." };

  return [addressLine, ownerLine, rightsLine, termsLine];
}

function ComparisonSummary({ contract, registry }: { contract: ConfirmedContractSnapshot; registry: ConfirmedRegistrySnapshot }) {
  const lines = compareDocuments(contract, registry);
  return <section className={styles.comparisonSummary}><div><ShieldCheck size={18} /><strong>문서 간 비교</strong></div><ul>{lines.map((line) => <li key={line.text}>{line.ok ? <CheckCircle2 size={15} /> : <AlertTriangle size={15} />}{line.text}</li>)}</ul></section>;
}
