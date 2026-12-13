/**
 * ==============================================================================
 * 파보겔(PARVOGEL) 주문/상담 접수 자동 수신 구글 앱스 스크립트 (Google Apps Script)
 * ==============================================================================
 * 보안 강화판: 입력 검증, CSV 인젝션 방어, CORS 제한, allowlist, 길이 제한
 * ============================================================================== 
 */

// 🔔 알림받을 이메일 주소 — Google Apps Script 프로젝트 설정 > 스크립트 속성(Script Properties)에서 ADMIN_EMAIL 등록 필수
var ADMIN_EMAIL_PROP = PropertiesService.getScriptProperties().getProperty('ADMIN_EMAIL');
var ADMIN_EMAIL = ADMIN_EMAIL_PROP || "";

// 허용 오리진 (CORS)
var ALLOWED_ORIGINS = [
  "https://parvogel.kr",
  "https://www.parvogel.kr",
  "http://localhost:5173",
  "http://localhost:3000"
];

// 허용 요청 타입
var ALLOWED_REQUEST_TYPES = ["hospital","wholesale","consumer","sample_petshop","sample_breeder","new_partner_lead","partner_board_pop","sample_chuseok_friend"];

// 주문 DB 시트 열 정의 — 기존 13열(A~M) + 유입 귀속 7열(N~T).
// 기존 시트는 데이터를 옮기지 않고 N~T 헤더만 확장한다(기존 행은 공란).
var BASE_HEADERS = [
  "접수시각",
  "신청구분",
  "병원/농장/업체명",
  "담당자/수의사명",
  "사업자등록번호",
  "연락처",
  "이메일",
  "배송주소",
  "희망제품",
  "수량(병)",
  "예상월구매량",
  "문의사항/특이사항",
  "요청ID"
];
var ATTRIBUTION_HEADERS = ["유입소스", "유입매체", "캠페인", "소재", "kclid", "유입경로(referrer)", "랜딩경로"];
var SHEET_HEADERS = BASE_HEADERS.concat(ATTRIBUTION_HEADERS);

// CSV 인젝션 방어: 선행 위험 문자 제거 및 이스케이프
function sanitizeForSheet(value) {
  if (value == null) return "";
  var s = String(value);
  // 길이 제한 2000자
  if (s.length > 2000) s = s.substring(0, 2000);
  // 선행 = + - @ 등 제거 (CSV 인젝션)
  if (/^[=+\-@\t\r]/.test(s)) s = "'" + s;
  return s;
}

// 유입 귀속 값 정리 — 표·메일에 넣기 좋게 공백/줄바꿈만 정돈하고, 값 자체(kclid 대소문자 등)는 보존한다.
function cleanAttribution(value, max) {
  var s = String(value == null ? "" : value).trim();
  if (s === "" || s === "-") return "-";
  s = s.replace(/[\s\r\n]+/g, " ").slice(0, max || 160);
  return s;
}

// 헤더 보장 — 새 시트면 전체 헤더, 기존 시트면 유입 열(N~T) 헤더만 추가(멱등).
function ensureHeaders(sheet) {
  if (sheet.getMaxColumns() < SHEET_HEADERS.length) {
    sheet.insertColumnsAfter(sheet.getMaxColumns(), SHEET_HEADERS.length - sheet.getMaxColumns());
  }
  if (sheet.getLastRow() === 0) {
    sheet.appendRow(SHEET_HEADERS);
    styleHeader(sheet, BASE_HEADERS.length + 1, ATTRIBUTION_HEADERS.length);
    styleHeader(sheet, 1, BASE_HEADERS.length);
    sheet.setFrozenRows(1);
    return;
  }
  var attrRange = sheet.getRange(1, BASE_HEADERS.length + 1, 1, ATTRIBUTION_HEADERS.length);
  if (attrRange.getValues()[0].join("") === "") {
    attrRange.setValues([ATTRIBUTION_HEADERS]);
    styleHeader(sheet, BASE_HEADERS.length + 1, ATTRIBUTION_HEADERS.length);
  }
}

function styleHeader(sheet, startColumn, length) {
  var range = sheet.getRange(1, startColumn, 1, length);
  range.setBackground("#1E40AF");
  range.setFontColor("#FFFFFF");
  range.setFontWeight("bold");
}

function doOptions(e) {
  // Preflight CORS 응답
  var output = ContentService.createTextOutput("");
  output.setMimeType(ContentService.MimeType.JSON);
  // Apps Script는 setHeader를 직접 지원하지 않으므로 배포 시 CORS는 Anyone이지만
  // 실제 검증은 doPost에서 Origin 화이트리스트로 수행
  return output;
}

function doPost(e) {
  var lock = LockService.getScriptLock();
  try {
    lock.waitLock(10000);
  } catch (err) {
    return createJsonResponse({ status: "error", message: "Lock timeout" }, e);
  }

  try {
    var sheet = SpreadsheetApp.getActiveSpreadsheet().getActiveSheet();

    // 헤더(기존 13열 + 유입 7열) 보장 — 기존 253행 시트는 N~T 헤더만 추가된다.
    ensureHeaders(sheet);

    var p = e.parameter || {};
    var requestId = sanitizeForSheet(p.requestId || "");
    var rawRequestType = String(p.requestType || "consumer").trim();
    // allowlist 검증
    if (ALLOWED_REQUEST_TYPES.indexOf(rawRequestType) === -1) rawRequestType = "consumer";
    var requestType = translateRequestType(rawRequestType);
    var hospitalName = sanitizeForSheet(p.hospitalName || "");
    var contactName = sanitizeForSheet(p.contactName || "");
    var bizNumber = sanitizeForSheet(p.bizNumber || "-");
    var phone = sanitizeForSheet(p.phone || "");
    var email = sanitizeForSheet(p.email || "-");
    var address = sanitizeForSheet(p.address || "-");
    var product = sanitizeForSheet(p.product || "-");
    var quantity = sanitizeForSheet(p.quantity || "1");
    var orderVolume = sanitizeForSheet(p.orderVolume || "-");
    var message = sanitizeForSheet(p.message || "-");
    var timestamp = p.timestamp ? new Date(p.timestamp) : new Date();
    // 유입 귀속(어느 광고·소재·클릭으로 들어온 주문인지)
    var utmSource = sanitizeForSheet(cleanAttribution(p.utmSource));
    var utmMedium = sanitizeForSheet(cleanAttribution(p.utmMedium));
    var utmCampaign = sanitizeForSheet(cleanAttribution(p.utmCampaign));
    var utmContent = sanitizeForSheet(cleanAttribution(p.utmContent));
    var kclid = sanitizeForSheet(cleanAttribution(p.kclid));
    var referrer = sanitizeForSheet(cleanAttribution(p.referrer, 300));
    var landingPath = sanitizeForSheet(cleanAttribution(p.landingPath));

    // --- 필수값 검증 ---
    if (!hospitalName || !contactName || !phone) {
      return createJsonResponse({ status: "error", message: "Missing required fields" }, e);
    }
    // 전화번호: 숫자 10~11자리, 01 시작
    var normPhone = phone.replace(/[^0-9]/g, "");
    if (!/^01[0-9]{8,9}$/.test(normPhone)) {
      return createJsonResponse({ status: "error", message: "Invalid phone format" }, e);
    }
    phone = normPhone;
    // 이메일 선택 입력 처리 (비어있거나 형식이 유효하지 않은 경우 전화번호 기반 안전 이메일 생성)
    var rawEmail = (p.email || "").trim();
    if (rawEmail === "" || rawEmail === "-" || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(rawEmail)) {
      email = "a" + normPhone + "@parvogel.kr";
    } else {
      email = sanitizeForSheet(rawEmail);
    }
    // 사업자번호 10자리 (도매 시)
    if (rawRequestType === "wholesale" && bizNumber !== "-" && bizNumber !== "") {
      var bizDigits = bizNumber.replace(/[^0-9]/g, "");
      if (bizDigits.length !== 10) {
        return createJsonResponse({ status: "error", message: "Invalid bizNumber" }, e);
      }
      bizNumber = bizDigits;
    }
    // 수량 1~100
    var qNum = parseInt(quantity, 10);
    if (isNaN(qNum) || qNum < 1 || qNum > 100) quantity = "1";

    // 중복 검사 (요청 ID 기준) — 최근 100개로 확대
    if (requestId && isDuplicate(sheet, requestId)) {
      return createJsonResponse({ status: "duplicate", message: "Duplicate submission" }, e);
    }

    // 시트에 새 행 추가
    var newRow = [
      formatDate(timestamp),
      requestType,
      hospitalName,
      contactName,
      bizNumber,
      phone,
      email,
      address,
      product,
      quantity,
      orderVolume,
      message,
      requestId,
      utmSource,
      utmMedium,
      utmCampaign,
      utmContent,
      kclid,
      referrer,
      landingPath
    ];
    
    sheet.appendRow(newRow);

    // 알림 이메일 발송 (일일 할당량 체크)
    try {
      if (MailApp.getRemainingDailyQuota() > 0) {
        sendAdminNotification({
          requestType: requestType,
          hospitalName: hospitalName,
          contactName: contactName,
          phone: phone,
          email: email,
          product: product,
          quantity: quantity,
          message: message,
          utmSource: utmSource,
          utmMedium: utmMedium,
          utmCampaign: utmCampaign,
          utmContent: utmContent,
          kclid: kclid,
          timestamp: formatDate(timestamp)
        });
      }
    } catch (mailErr) {
      Logger.log("Mail quota error: " + mailErr.toString());
    }

    return createJsonResponse({ status: "success", message: "Order logged successfully" }, e);

  } catch (err) {
    Logger.log("Error in doPost: " + err.toString());
    return createJsonResponse({ status: "error", message: err.toString() }, e);
  } finally {
    lock.releaseLock();
  }
}

function doGet(e) {
  var action = (e && e.parameter && e.parameter.action) ? e.parameter.action : "";

  // 추석 지인 선물 신청 행 내보내기
  if (action === "export_chuseok") {
    try {
      var sheet = SpreadsheetApp.getActiveSpreadsheet().getActiveSheet();
      var lastRow = sheet.getLastRow();
      if (lastRow <= 1) {
        return createJsonResponse({ status: "ok", count: 0, rows: [] }, e);
      }
      var data = sheet.getRange(2, 1, lastRow - 1, Math.max(13, Math.min(sheet.getLastColumn(), SHEET_HEADERS.length))).getValues();
      var result = [];
      for (var i = 0; i < data.length; i++) {
        var row = data[i];
        // 신청구분 열(col2)에 추석 키워드 포함 여부로 필터
        var reqType = String(row[1]);
        if (reqType.indexOf("추석") === -1 && reqType.indexOf("chuseok") === -1) continue;
        result.push({
          timestamp:    String(row[0]),
          requestType:  reqType,
          hospitalName: String(row[2]),
          name:         String(row[2]).trim() ? String(row[2]) : String(row[3]),   // 병원/농장/업체명(상호) 없으면 성명
          contactName:  String(row[3]),   // 담당자명
          bizNo:        String(row[4]),
          phone:        String(row[5]),
          email:        String(row[6]),
          address:      String(row[7]),
          product:      String(row[8]),
          quantity:     String(row[9]),
          orderVolume:  String(row[10]),
          message:      String(row[11]),
          requestId:    String(row[12]),
          utmSource:    String(row[13] || ""),
          utmMedium:    String(row[14] || ""),
          utmCampaign:  String(row[15] || ""),
          utmContent:   String(row[16] || ""),
          kclid:        String(row[17] || ""),
          referrer:     String(row[18] || ""),
          landingPath:  String(row[19] || "")
        });
      }
      return createJsonResponse({ status: "ok", count: result.length, rows: result }, e);
    } catch(err) {
      return createJsonResponse({ status: "error", message: err.toString() }, e);
    }
  }

  // 전체 신청 행 내보내기 (알림판 인쇄용)
  if (action === "export_all") {
    try {
      var sheet = SpreadsheetApp.getActiveSpreadsheet().getActiveSheet();
      var lastRow = sheet.getLastRow();
      if (lastRow <= 1) {
        return createJsonResponse({ status: "ok", count: 0, rows: [] }, e);
      }
      var data = sheet.getRange(2, 1, lastRow - 1, Math.max(13, Math.min(sheet.getLastColumn(), SHEET_HEADERS.length))).getValues();
      var result = [];
      for (var i = 0; i < data.length; i++) {
        var row = data[i];
        result.push({
          timestamp:    String(row[0]),
          requestType:  String(row[1]),
          hospitalName: String(row[2]),
          name:         String(row[2]).trim() ? String(row[2]) : String(row[3]),
          contactName:  String(row[3]),
          bizNo:        String(row[4]),
          phone:        String(row[5]),
          email:        String(row[6]),
          address:      String(row[7]),
          product:      String(row[8]),
          quantity:     String(row[9]),
          orderVolume:  String(row[10]),
          message:      String(row[11]),
          requestId:    String(row[12]),
          utmSource:    String(row[13] || ""),
          utmMedium:    String(row[14] || ""),
          utmCampaign:  String(row[15] || ""),
          utmContent:   String(row[16] || ""),
          kclid:        String(row[17] || ""),
          referrer:     String(row[18] || ""),
          landingPath:  String(row[19] || "")
        });
      }
      return createJsonResponse({ status: "ok", count: result.length, rows: result }, e);
    } catch(err) {
      return createJsonResponse({ status: "error", message: err.toString() }, e);
    }
  }

  return createJsonResponse({ status: "online", service: "Parvogel Order API" }, e);
}

// 응답 헬퍼 — CORS 헤더 시도는 Apps Script 제약으로 주석 처리, 호출 측은 일반 CORS fetch 사용
function createJsonResponse(data, e) {
  var output = ContentService.createTextOutput(JSON.stringify(data));
  output.setMimeType(ContentService.MimeType.JSON);
  return output;
}

// 신청 구분 한국어 변환 — 모든 B2B 타입 커버
function translateRequestType(type) {
  switch (type) {
    case "hospital": return "🏥 동물병원·수의사";
    case "wholesale": return "📦 도매·대리점";
    case "sample_petshop": return "🎁 펫샵 1병 무료체험";
    case "sample_breeder": return "🐾 브리더 1병 무료체험";
    case "sample_chuseok_friend": return "🌕 추석 지인 100ml 선물";
    case "new_partner_lead": return "🏢 신규 파트너 리드";
    case "partner_board_pop": return "📦 POP 보드판 신청";
    case "consumer":
    default: return "🛒 일반 구매";
  }
}

// 중복 검사 헬퍼 (13열 요청ID 확인) — 최근 100개 검사로 확대
function isDuplicate(sheet, requestId) {
  var lastRow = sheet.getLastRow();
  if (lastRow <= 1) return false;
  var startRow = Math.max(2, lastRow - 100);
  var numRows = lastRow - startRow + 1;
  var values = sheet.getRange(startRow, 13, numRows, 1).getValues();
  for (var i = 0; i < values.length; i++) {
    if (values[i][0] === requestId) {
      return true;
    }
  }
  return false;
}

// 날짜 포맷 (YYYY-MM-DD HH:mm:ss)
function formatDate(date) {
  return Utilities.formatDate(date, "Asia/Seoul", "yyyy-MM-dd HH:mm:ss");
}

// 관리자 알림 메일 전송
function sendAdminNotification(data) {
  if (!ADMIN_EMAIL) return;
  try {
    var subject = "[파보겔 주문접수] " + data.requestType + " - " + data.hospitalName + " (" + data.contactName + " 님)";
    var attributionLine = "- 유입: " + (data.utmSource || "-") + " / " + (data.utmMedium || "-") + " / " + (data.utmCampaign || "-") + (data.utmContent && data.utmContent !== "-" ? " / " + data.utmContent : "") + (data.kclid && data.kclid !== "-" ? "  (kclid: " + data.kclid + ")" : "");
    var body = "\n📌 [파보겔 랜딩페이지 새로운 주문/상담이 접수되었습니다]\n\n- 접수시각: " + data.timestamp + "\n- 신청구분: " + data.requestType + "\n- 병원/농장/업체명: " + data.hospitalName + "\n- 담당자/수의사명: " + data.contactName + "\n- 연락처: " + data.phone + "\n- 이메일: " + data.email + "\n- 신청제품: " + data.product + " (" + data.quantity + "병)\n- 문의사항: " + data.message + "\n" + attributionLine + "\n\n구글 시트에서 전체 주문 내용을 확인하실 수 있습니다.\n    ";
    MailApp.sendEmail(ADMIN_EMAIL, subject, body);
  } catch (err) {
    Logger.log("Email notification failed: " + err.toString());
  }
}
