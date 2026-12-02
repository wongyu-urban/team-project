const WEEK3_FOLDER_ID = '1ZDO6Kf04TKx9bMP1CT1WBgbG8bPBZ0ON';
const MAX_IMAGE_BYTES = 15 * 1024 * 1024;
const ALLOWED_TYPES = ['image/jpeg', 'image/png', 'image/webp'];
const SITE_CODES = [
  'H01','M01','H02','M02','H03','M03','H05','M05','H06','M06','H07','M07',
  'H08','M08','H09','M09','H10','M10','H11','M11','H12','M12','H13','M13',
  'H15','M15','H16','M16','H17','M17','H18','M18','H19','M19','H20','M20',
  'H21','M21','H22','M22','H23','M23','H24','M24','H25','M25'
];

function doGet() {
  return HtmlService.createHtmlOutputFromFile('Upload')
    .setTitle('WEEK 3 사진 수집')
    .setXFrameOptionsMode(HtmlService.XFrameOptionsMode.ALLOWALL);
}

function uploadPhoto(form) {
  if (!form || SITE_CODES.indexOf(String(form.site)) === -1) {
    throw new Error('수집 위치를 다시 선택해 주세요.');
  }

  const photo = form.photo;
  if (!photo || typeof photo.getBytes !== 'function') throw new Error('업로드할 사진을 선택해 주세요.');

  const source = validateSource_(String(form.source || '').trim());
  const captureDate = validateDate_(String(form.captureDate || '').trim());
  const note = String(form.note || '').trim().slice(0, 500);
  const site = String(form.site);
  const folder = DriveApp.getFolderById(WEEK3_FOLDER_ID);
  const mimeType = photo.getContentType();
  const bytes = photo.getBytes();
  if (ALLOWED_TYPES.indexOf(mimeType) === -1 || !bytes.length || bytes.length > MAX_IMAGE_BYTES) {
    throw new Error('JPG, PNG, WebP 형식의 15MB 이하 사진만 올릴 수 있습니다.');
  }

  const originalName = sanitizeName_(photo.getName() || 'photo');
  const dateLabel = captureDate || '날짜미상';
  const storedName = 'W3_' + site + '_' + dateLabel + '_' + originalName;
  photo.setName(storedName);
  const file = folder.createFile(photo);
  file.setDescription(JSON.stringify({
    week: 3,
    site: site,
    captureDate: captureDate,
    source: source,
    note: note,
    savedAt: new Date().toISOString()
  }));

  return { site: site, name: file.getName(), url: file.getUrl() };
}

function validateSource_(value) {
  if (!value) return '';
  if (!/^https?:\/\//i.test(value)) throw new Error('출처 링크는 http 또는 https 주소로 입력해 주세요.');
  return value.slice(0, 2000);
}

function validateDate_(value) {
  if (!value) return '';
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value)) throw new Error('촬영일을 확인해 주세요.');
  return value;
}

function sanitizeName_(name) {
  return String(name).replace(/[\\/:*?"<>|\u0000-\u001f]/g, '_').slice(0, 180);
}
