"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { AlertCircle, Bookmark, Check, Download, ExternalLink, Info } from "lucide-react";
import { PrecedentListItem, PrecedentModal } from "@/components/precedent-ui";
import { StatuteExcerpt } from "@/components/statute-excerpt";
import {
  CERTIFIED_LETTER_FOLLOW_UP_TITLES,
  mapCertifiedLetterPrecedent,
  saveCertifiedLetterResult,
} from "@/lib/certified-letter-api";
import type { CertifiedLetterResult } from "@/lib/certified-letter-api";
import type { CaseBasis } from "@/lib/demo-types";
import { statuteOfficialUrl } from "@/lib/statute-link";
import { createClient } from "@/lib/supabase/client";
import styles from "../feature-demo.module.css";

export type GeneratedLetter = {
  draftId: string;
  generatedAt: Date;
  result: CertifiedLetterResult;
};

export function ResultStage({ letter, onRestart }: {
  letter: GeneratedLetter;
  onRestart: () => void;
}) {
  const { generatedAt, result } = letter;
  const router = useRouter();
  const [senderDeliveryAddress, setSenderDeliveryAddress] = useState("");
  const [recipientDeliveryAddress, setRecipientDeliveryAddress] = useState("");
  const [saveStatus, setSaveStatus] = useState<"idle" | "saving" | "saved">("idle");
  const [saveError, setSaveError] = useState("");
  const [precedentModal, setPrecedentModal] = useState<{ precedent: CaseBasis; initialView: "detail" | "fullText" } | null>(null);
  const relatedPrecedents = result.similar_precedents.map(mapCertifiedLetterPrecedent);
  const generatedDate = new Intl.DateTimeFormat("ko-KR", { year: "numeric", month: "long", day: "numeric" }).format(generatedAt);

  async function saveToLibrary() {
    if (saveStatus !== "idle") return;
    setSaveError("");
    setSaveStatus("saving");
    try {
      const supabase = createClient();
      const { data: { session } } = await supabase.auth.getSession();
      if (!session?.access_token) {
        setSaveStatus("idle");
        router.push("/login?next=/certified-letter");
        return;
      }
      await saveCertifiedLetterResult(letter.draftId, session.access_token);
      setSaveStatus("saved");
    } catch (saveResultError) {
      setSaveStatus("idle");
      setSaveError(
        saveResultError instanceof Error
          ? saveResultError.message
          : "내용증명 결과를 저장하지 못했습니다.",
      );
    }
  }

  return (
    <>
      <section className={styles.deliveryInfo} aria-labelledby="delivery-info-title">
        <div>
          <h2 id="delivery-info-title">발송 정보 입력</h2>
          <p>내용증명에 적을 실제 발신·수신 주소를 입력해 주세요. 계약 목적물 주소와 다를 수 있으며, 입력한 주소는 문서와 PDF에만 반영됩니다.</p>
        </div>
        <div className={styles.deliveryAddressFields}>
          <label htmlFor="sender-delivery-address">
            <span>발신인 송달 주소</span>
            <strong>{result.document.sender.name}</strong>
            <input
              id="sender-delivery-address"
              placeholder="예: 서울특별시 ○○구 ○○로 00, ○○동 ○○호"
              value={senderDeliveryAddress}
              onChange={(event) => setSenderDeliveryAddress(event.target.value)}
            />
          </label>
          <label htmlFor="recipient-delivery-address">
            <span>수신인 송달 주소</span>
            <strong>{result.document.recipient.name}</strong>
            <input
              id="recipient-delivery-address"
              placeholder="예: 서울특별시 ○○구 ○○로 00, ○○동 ○○호"
              value={recipientDeliveryAddress}
              onChange={(event) => setRecipientDeliveryAddress(event.target.value)}
            />
          </label>
        </div>
      </section>
      <article className={styles.letterPaper}>
        <h2 className={styles.letterDocumentHeading}>내용증명</h2>
        <dl className={styles.letterParties}>
          <div>
            <dt>발신인</dt>
            <dd><strong>{result.document.sender.name}</strong>{senderDeliveryAddress && <span>{senderDeliveryAddress}</span>}</dd>
          </div>
          <div>
            <dt>수신인</dt>
            <dd><strong>{result.document.recipient.name}</strong>{recipientDeliveryAddress && <span>{recipientDeliveryAddress}</span>}</dd>
          </div>
        </dl>
        <div className={styles.letterSubject}><span>제목</span><strong>{result.document.title}</strong></div>
        <div className={styles.letterBody} style={{ whiteSpace: "pre-wrap" }}>{result.document.body}</div>
        <footer className={styles.letterClosing}>
          <p><span>작성일</span><strong>{generatedDate}</strong></p>
          <p><span>발신인</span><strong>{result.document.sender.name} (서명 또는 날인)</strong></p>
        </footer>
      </article>
      <div className={styles.draftNotice}>
        <Info size={18} aria-hidden="true" />
        <div className={styles.draftNoticeCopy}>
          <strong>발송 전 확인해 주세요</strong>
          <p>이 문서는 AI가 작성한 법률 검토 전 초안입니다.</p>
          <p>
            내용증명에 작성한 내용은 향후 분쟁이나 소송에서 중요한 자료로 쓰일 수 있으며, 의도와 다르게 해석될 여지가 있습니다.
            발송 전에 사실관계와 표현을 꼼꼼히 살펴보시고, 필요시 법률 전문가의 도움을 받아보세요.
          </p>
        </div>
      </div>
      <div className={styles.letterAnalysisGrid}>
        <section className={styles.panel}><h2>작성 전략</h2><p className={styles.panelLead}>{result.strategy_summary}</p></section>
        <section className={styles.panel}><h2>다음 단계</h2><div className={styles.exampleList}>{result.follow_up_actions.map((step) => <p key={`${step.order}-${step.action}`}><b>{String(step.order).padStart(2, "0")} {CERTIFIED_LETTER_FOLLOW_UP_TITLES[step.order - 1] ?? "다음 단계"}</b><span>{step.action}</span></p>)}</div></section>
      </div>
      <section className={styles.panel} style={{ marginTop: 18 }}>
        <h2>관련 근거</h2>
        <details className={styles.detailDisclosure}>
          <summary>관련 법령 {result.statute_evidence.length}건</summary>
          {result.statute_evidence.length > 0 ? result.statute_evidence.map((statute) => (
            <article className={styles.basisCard} key={`${statute.statute_id ?? statute.law_name}-${statute.article_label}`}>
              <strong>{statute.law_name} {statute.article_label}</strong>
              <StatuteExcerpt text={statute.content} />
              <span>{statute.explanation}</span>
              <a href={statute.source_url ?? statuteOfficialUrl(statute.law_name, statute.article_label)} target="_blank" rel="noreferrer">국가법령정보센터에서 원문 보기 <ExternalLink size={14} /></a>
            </article>
          )) : <p>이 내용증명에 직접 연결된 법령 근거는 없습니다.</p>}
        </details>
        <details className={styles.detailDisclosure}>
          <summary>관련 판례 {relatedPrecedents.length}건</summary>
          {relatedPrecedents.map((precedent) => <PrecedentListItem key={precedent.precedentId} onOpenDetail={() => setPrecedentModal({ precedent, initialView: "detail" })} onOpenFullText={() => setPrecedentModal({ precedent, initialView: "fullText" })} precedent={precedent} />)}
        </details>
      </section>
      <section className={styles.preflight}><h2>발송 전에 확인하세요</h2>{["수신인과 발신인의 이름·주소가 정확한지", "계약 종료일·보증금·반환 기한이 실제 사실과 같은지", "계약서·입금내역·대화 기록을 별도로 보관했는지", "우체국 발송본과 배달증명 등 발송 기록을 보관할지"].map((item) => <p key={item}><Check size={16} />{item}</p>)}</section>
      {saveError && <div className={styles.validationNotice} role="alert"><AlertCircle size={19} /><div><strong>보관함에 저장하지 못했습니다</strong><span>{saveError}</span></div></div>}
      <div className={styles.actions}><button className={styles.secondaryButton} type="button" onClick={() => window.print()}><Download size={16} />인쇄·PDF 저장</button><button className={styles.secondaryButton} type="button" disabled={saveStatus !== "idle"} onClick={() => void saveToLibrary()}><Bookmark size={16} />{saveStatus === "saving" ? "저장 중..." : saveStatus === "saved" ? "보관함에 저장됨" : "보관함에 저장"}</button><button className={styles.primaryButton} type="button" onClick={onRestart}>새 내용증명 작성</button></div>
      {precedentModal && <PrecedentModal initialView={precedentModal.initialView} onClose={() => setPrecedentModal(null)} precedent={precedentModal.precedent} />}
    </>
  );
}
