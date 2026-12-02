(() => {
  "use strict";
  const mount = document.getElementById("drive-uploader-mount");
  const endpoint = window.WEEK3_APPS_SCRIPT_CONFIG?.webAppUrl || "";
  if (!mount) return;
  if (!endpoint) {
    const message = document.createElement("p");
    message.className = "caption";
    message.textContent = "Google Apps Script 웹 앱 주소를 연결하면 이곳에서 사진을 Drive에 바로 저장할 수 있습니다.";
    mount.append(message);
    return;
  }
  let parsed;
  try { parsed = new URL(endpoint); } catch {
    mount.textContent = "Apps Script 웹 앱 주소 설정을 확인해 주세요.";
    return;
  }
  if (parsed.protocol !== "https:" || parsed.hostname !== "script.google.com" || !/^\/macros\/s\/[^/]+\/exec\/?$/.test(parsed.pathname)) {
    mount.textContent = "Apps Script의 배포된 웹 앱 URL(/exec)을 설정해 주세요.";
    return;
  }
  const frame = document.createElement("iframe");
  frame.title = "WEEK 3 사진 Drive 업로더";
  frame.src = parsed.href;
  frame.loading = "lazy";
  frame.referrerPolicy = "no-referrer";
  mount.append(frame);
  const open = document.createElement("a");
  open.href = parsed.href;
  open.target = "_blank";
  open.rel = "noopener noreferrer";
  open.textContent = "로그인이나 업로드 창이 열리지 않으면 별도 창에서 열기";
  mount.append(open);
})();
