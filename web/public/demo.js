'use strict';
const frame=document.getElementById('view'),link=document.getElementById('open-page');
for(const b of document.querySelectorAll('[data-page]'))b.onclick=()=>{if(!confirm('Dừng phiên đang chạy và mở trang đã chọn? Nếu đổi chế độ vật lý, áp dụng tại Device setup trước.'))return;frame.src=b.dataset.page;link.href=b.dataset.page;for(const x of document.querySelectorAll('[data-page]'))x.className='button '+(x===b?'primary':'secondary');};
