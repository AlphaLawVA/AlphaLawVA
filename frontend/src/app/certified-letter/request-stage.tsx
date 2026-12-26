"use client";

import { AlertCircle, FileText, Info } from "lucide-react";
import type { ConfirmedContractSnapshot } from "@/lib/demo-types";
import styles from "../feature-demo.module.css";

export type LetterRequestForm = {
  senderRole: "lessee" | "lessor" | "buyer" | "seller";
  purpose: string;
  facts: string;
  deadlineMode: "date" | "none" | "";
  requestedDeadline: string;
};

export const emptyLetterRequest: LetterRequestForm = {
  senderRole: "lessee",
  purpose: "",
  facts: "",
  deadlineMode: "",
  requestedDeadline: "",
};

const purposeExample = "예: 계약 종료 후 보증금 전액을 반환받고 싶습니다.";
const factsExample =
  "예: 계약서에 기재된 종료일이 지났지만 보증금을 돌려받지 못했습니다. 임대인에게 반환을 요청했지만 아직 지급되지 않았습니다.";

/** 사용자 기기 기준 오늘 날짜. 날짜 입력칸의 값과 같은 YYYY-MM-DD 형식이라 문자열로 비교할 수 있다. */
function todayInputValue() {
  const now = new Date();
  const month = String(now.getMonth() + 1).padStart(2, "0");
  const day = String(now.getDate()).padStart(2, "0");
  return `${now.getFullYear()}-${month}-${day}`;
}

/** 빠지거나 잘못된 입력이 있으면 안내 문구를, 없으면 빈 문자열을 돌려준다. */
export function findRequestError({ deadlineMode, purpose, requestedDeadline }: LetterRequestForm) {
  if (purpose.trim().length < 2) {
    return "내용증명으로 달성하려는 목적을 조금 더 구체적으로 적어주세요.";
  }
  if (!deadlineMode) {
    return "이행 기한을 지정할지, 기한 없이 작성할지 선택해 주세요.";
  }
  if (deadlineMode === "date" && !requestedDeadline) {
    return "상대방에게 요구할 이행 기한을 선택해 주세요.";
  }
  if (deadlineMode === "date" && requestedDeadline < todayInputValue()) {
    return "이미 지난 날짜는 이행 기한으로 정할 수 없습니다. 오늘 또는 그 이후 날짜를 선택해 주세요.";
  }
  return "";
}

export function RequestStage({ contractType, error, form, onBack, onChange, onClearError, onSubmit }: {
  contractType: ConfirmedContractSnapshot["contractType"];
  error: string;
  form: LetterRequestForm;
  onBack: () => void;
  onChange: (form: LetterRequestForm) => void;
  onClearError: () => void;
  onSubmit: () => void;
}) {
  const { deadlineMode, facts, purpose, requestedDeadline, senderRole } = form;
  const isSale = contractType === "매매";
  const contractAmountSummary = isSale
    ? "매매대금, 계약금·중도금·잔금(있는 경우)"
    : contractType === "월세"
      ? "보증금과 월세"
      : "전세보증금";

  function changeDeadline(change: Partial<LetterRequestForm>) {
    onChange({ ...form, ...change });
    onClearError();
  }

  return (
    <div className={styles.split}>
      <section className={styles.panel}>
        <h2>요청과 사실관계를 알려주세요</h2>
        <p className={styles.panelLead}>계약서에 없는 현재 상황과 요구사항을 추가로 입력해 주세요. 법률 용어를 몰라도 괜찮습니다. 원하는 결과와 실제 있었던 일을 나누어 적어주세요.</p>
        <div className={styles.field}><label htmlFor="sender-role">내용증명 발신자</label><select id="sender-role" value={senderRole} onChange={(event) => onChange({ ...form, senderRole: event.target.value as LetterRequestForm["senderRole"] })}>{isSale ? <><option value="buyer">매수인</option><option value="seller">매도인</option></> : <><option value="lessee">임차인</option><option value="lessor">임대인</option></>}</select></div>
        <div className={styles.field}>
          <label htmlFor="letter-purpose">상대방에게 무엇을 요구하고 싶나요?</label>
          <p className={styles.fieldGuide} id="letter-purpose-guide">보증금 반환, 수리, 계약 해지 등 내용증명을 통해 원하는 결과를 간단히 적어주세요.</p>
          <textarea aria-describedby="letter-purpose-guide" id="letter-purpose" placeholder={purposeExample} value={purpose} onChange={(event) => onChange({ ...form, purpose: event.target.value })} />
        </div>
        <div className={styles.field}>
          <label htmlFor="letter-facts">어떤 일이 있었는지 알려주세요.</label>
          <p className={styles.fieldGuide} id="letter-facts-guide">계약일, 문제 발생 시점, 상대방에게 요청한 내용과 현재 상황을 확인된 사실 중심으로 적어주세요.</p>
          <textarea aria-describedby="letter-facts-guide" id="letter-facts" placeholder={factsExample} value={facts} onChange={(event) => onChange({ ...form, facts: event.target.value })} />
        </div>
        <div className={styles.field}>
          <fieldset className={styles.deadlineFieldset}>
            <legend>희망 이행 기한</legend>
            <p className={styles.fieldGuide} id="requested-deadline-guide">
              상대방이 이행해야 할 사항이 있는 경우에는 기한을 지정해 주세요.<br />
              별도의 이행 요구 없이 의사를 통지하는 경우에는 기한을 지정하지 않을 수 있습니다.
            </p>
            <div className={styles.deadlineChoices}>
              <label className={deadlineMode === "date" ? styles.deadlineChoiceActive : undefined}>
                <input
                  checked={deadlineMode === "date"}
                  name="deadline-mode"
                  type="radio"
                  value="date"
                  onChange={() => changeDeadline({ deadlineMode: "date" })}
                />
                <span>기한 지정</span>
              </label>
              <label className={deadlineMode === "none" ? styles.deadlineChoiceActive : undefined}>
                <input
                  checked={deadlineMode === "none"}
                  name="deadline-mode"
                  type="radio"
                  value="none"
                  onChange={() => changeDeadline({ deadlineMode: "none", requestedDeadline: "" })}
                />
                <span>기한 미지정 (의사 통지)</span>
              </label>
            </div>
            {deadlineMode === "date" && (
              <input
                aria-describedby="requested-deadline-guide"
                id="requested-deadline"
                min={todayInputValue()}
                type="date"
                value={requestedDeadline}
                onChange={(event) => changeDeadline({ requestedDeadline: event.target.value })}
              />
            )}
            {deadlineMode === "none" && (
              <p className={styles.deadlineWarning} role="note">
                <Info size={17} aria-hidden="true" />
                상대방에게 지급·반환 등 이행을 요구한다면 기한을 지정해 주세요. 이 선택은 별도의 이행 요구 없이 의사를 통지하는 경우에 적합합니다.
              </p>
            )}
          </fieldset>
        </div>
        {error && <div className={styles.validationNotice} role="alert"><AlertCircle size={19} /><div><strong>입력 내용을 확인해주세요</strong><span>{error}</span></div></div>}
        <div className={styles.actions}><button className={styles.secondaryButton} type="button" onClick={onBack}>이전</button><button className={styles.primaryButton} type="button" onClick={onSubmit}><FileText size={17} />초안 만들기</button></div>
      </section>
      <aside className={styles.sidePanel}>
        <h2>확인된 계약 정보</h2>
        <div className={styles.exampleList}>
          <p>
            <b>계약 기본정보</b>
            <span>{isSale
              ? "계약일, 계약한 집의 주소, 인도일·소유권 이전일(있는 경우)"
              : "계약일, 임대차 기간, 계약한 집의 주소"}</span>
          </p>
          <p>
            <b>당사자 정보</b>
            <span>{isSale ? "매도인·매수인의 이름과 주소" : "임대인·임차인의 이름과 주소"}</span>
          </p>
          <p><b>금액 정보</b><span>{contractAmountSummary}</span></p>
          <p><b>특약 사항</b><span>앞에서 확인한 계약서 특약</span></p>
        </div>
      </aside>
    </div>
  );
}
