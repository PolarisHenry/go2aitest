#!/usr/bin/env node

import { connectBrowser, getTargetPage, parseArgs } from "../src/utils.js";

const args = parseArgs(process.argv);
const browser = await connectBrowser();
const targetId = args.target || args["target-id"] || null;
const page = await getTargetPage(browser, args.tab, targetId);

const maxRows = parseInt(args.limit, 10) || 20;

const result = await page.evaluate((limit) => {
  function dedupeString(str) {
    if (!str || str.length < 2) return str;
    const half = Math.floor(str.length / 2);
    if (str.slice(0, half) === str.slice(half)) {
      return str.slice(0, half);
    }
    return str;
  }

  // 1. Locate primary table container
  const elTable = document.querySelector(".el-table, .ant-table, table");
  if (!elTable) {
    return { error: "页面中未找到表格 (table / el-table / ant-table)" };
  }

  // 2. Extract headers
  let ths = Array.from(
    elTable.querySelectorAll(".el-table__header th, .ant-table-thead th, thead th")
  );
  if (ths.length === 0) {
    ths = Array.from(elTable.querySelectorAll("th"));
  }

  const seenHeaders = new Set();
  const headers = [];
  for (const th of ths) {
    let txt = dedupeString(th.textContent.trim().replace(/\s+/g, " "));
    if (!txt || txt === "#" || seenHeaders.has(txt)) {
      // keep empty or dedupe index column
      if (txt && !seenHeaders.has(txt)) {
        seenHeaders.add(txt);
        headers.push(txt);
      }
    } else {
      seenHeaders.add(txt);
      headers.push(txt);
    }
  }

  // 3. Extract body rows (use main body table to avoid fixed clones)
  let trs = [];
  const bodyWrapper = elTable.querySelector(".el-table__body-wrapper");
  if (bodyWrapper) {
    trs = Array.from(bodyWrapper.querySelectorAll("tbody tr")).filter((tr) => tr.querySelectorAll("td").length > 0);
  } else {
    const bodyTable = elTable.querySelector(".el-table__body") || elTable;
    trs = Array.from(bodyTable.querySelectorAll("tbody tr, tr")).filter((tr) => tr.querySelectorAll("td").length > 0);
  }

  // 4. Pagination metadata
  const totalEl = document.querySelector(".el-pagination__total, .ant-pagination-total-text");
  const paginationTotal = totalEl ? totalEl.innerText.trim() : null;
  const pageEl = document.querySelector(".el-pager .is-active, .ant-pagination-item-active");
  const currentPage = pageEl ? pageEl.innerText.trim() : null;

  const totalCount = trs.length;
  const rows = [];

  for (let i = 0; i < Math.min(trs.length, limit); i++) {
    const tr = trs[i];
    const tds = Array.from(tr.querySelectorAll("td"));
    const rowData = [];
    for (const td of tds) {
      let cell = (td.innerText || td.textContent || "").trim().replace(/\s+/g, " ");
      cell = dedupeString(cell);
      rowData.push(cell);
    }
    if (rowData.some((c) => c.length > 0)) {
      rows.push(rowData);
    }
  }

  return { headers, totalCount, paginationTotal, currentPage, rows };
}, maxRows);

await browser.disconnect();

if (result.error) {
  console.error(`✗ ${result.error}`);
  process.exit(1);
}

if (args.json) {
  console.log(JSON.stringify(result, null, 2));
} else {
  const totalDisplay = result.paginationTotal
    ? `${result.paginationTotal} (本页显示 ${result.rows.length} 条)`
    : `显示前 ${result.rows.length} / 共 ${result.totalCount} 行`;
  console.log(`\n📊 表格数据提取结果 (${totalDisplay}):`);
  console.log("------------------------------------------------------------");

  if (result.headers.length > 0) {
    console.log(`| ${result.headers.join(" | ")} |`);
    console.log(`| ${result.headers.map(() => "---").join(" | ")} |`);
  }

  for (const row of result.rows) {
    // If headers exist, match row length or pad
    const rowSlice = result.headers.length > 0 ? row.slice(0, result.headers.length) : row;
    console.log(`| ${rowSlice.join(" | ")} |`);
  }
  console.log("------------------------------------------------------------\n");
}
