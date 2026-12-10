// 6장 예제용 가상 PDF 두 개를 만듭니다: 글자가 든 PDF(보험 요약서)와 그림만 든 '스캔본' PDF(진료비 영수증). 실행: node tools/make_sample_pdf.js
const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch();
  const p = await b.newPage();
  await p.setContent(`<html><meta charset="utf-8"><body style="font-family:sans-serif;padding:40px;line-height:1.7">
  <h2>실손의료보험 보장 요약서 (가상)</h2>
  <p>계약자: 하린 · 증권번호: HL-2025-00931 · 보험기간: 2025년 4월 1일 ~ 2045년 3월 31일</p>
  <h3>1. 보장 내용</h3>
  <p>치과 치료 중 보존 치료(신경 치료 포함)는 급여 항목에 한해 보장하며, 1회 외래 자기부담금은 1만 원입니다.</p>
  <p>임플란트 등 비급여 보철 치료는 보장하지 않습니다.</p>
  <h3>2. 청구 방법</h3>
  <p>진료비 영수증과 진료비 세부내역서를 앱으로 제출합니다. 청구는 진료일로부터 3년 안에 해야 합니다.</p>
  </body></html>`);
  await p.pdf({ path: 'code/sample_docs/insurance_summary.pdf', format: 'A4' });
  // 스캔본 흉내: 영수증을 그림(PNG)으로 찍은 뒤, 그 그림만 PDF 에 넣습니다. → PDF 안에 글자 정보가 없습니다.
  await p.setViewportSize({ width: 600, height: 220 });
  await p.setContent(`<html><meta charset="utf-8"><body style="font-family:sans-serif;padding:24px;background:#fbfaf5">
  <h2 style="margin:0 0 8px">진료비 영수증 (가상)</h2>
  <p>환자: 하린 · 진료일: 2026년 12월 3일 · 서초 연세치과</p>
  <p>진료 내용: 왼쪽 아래 어금니 신경 치료 (2회차)</p>
  <p>급여 본인부담 32,400원 · 비급여 47,600원 · <b>합계 80,000원</b></p>
  </body></html>`);
  const png = await p.screenshot({ type: 'png' });
  await p.setContent(`<html><body style="margin:0"><img style="width:100%" src="data:image/png;base64,${png.toString('base64')}"></body></html>`);
  await p.pdf({ path: 'code/sample_docs/receipt_2026-12-03_scan.pdf', format: 'A5' });
  await b.close();
})();
