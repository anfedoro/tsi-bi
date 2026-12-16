const slides = Array.from(document.querySelectorAll("article"));
const previous = document.getElementById("prev");
const next = document.getElementById("next");
let index;
function showSlide() {
  const page = Number(location.hash.slice(1));
  index = Number.isInteger(page) && page >= 1 && page <= slides.length ? page - 1 : 0;
  slides.forEach((s,i)=>s.hidden=i!==index);
  previous.disabled=index===0;
  next.disabled=index===slides.length-1;
  document.getElementById("page").textContent=(index+1)+" / "+slides.length;
  const heading=slides[index].querySelector("h1");
  document.title=heading.textContent+" | Hedge Lab";
  heading.focus({preventScroll:true});
}
function move(step) {
  const dest=index+step;
  if (slides[dest]) location.hash=String(dest+1);
}
previous.onclick=()=>move(-1);
next.onclick=()=>move(1);
window.addEventListener("hashchange",showSlide);
window.addEventListener("keydown",event=>{
  if (event.altKey||event.metaKey||event.ctrlKey||event.shiftKey) return;
  if(event.key==="ArrowRight") move(1);
  if(event.key==="ArrowLeft") move(-1);
});
showSlide();
