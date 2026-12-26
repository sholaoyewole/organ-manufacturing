const brief = document.querySelector("#brief");
const feed = document.querySelector("#feed");
const topic = document.querySelector("#topic");
const search = document.querySelector("#search");
const status = document.querySelector("#status");
const older = document.querySelector("#older");
const formatter = new Intl.DateTimeFormat("en-US", {
  dateStyle: "medium",
  timeZone: "UTC",
});

function dateLabel(value) {
  const parsed = new Date(value);
  return Number.isNaN(parsed.getTime()) ? value : formatter.format(parsed);
}

function element(tag, content, className) {
  const node = document.createElement(tag);
  node.textContent = content;
  if (className) node.className = className;
  return node;
}

function card(item, editorial) {
  const article = document.createElement("article");
  const title = document.createElement("h3");
  const link = element("a", item.title);
  const source = new URL(item.url);
  if (source.protocol === "https:") link.href = source.href;
  title.append(link);
  article.append(
    element("p", [item.topic, dateLabel(item.date), item.type].join(" · "), "meta"),
    title,
  );
  if (editorial) {
    article.append(element("p", item.finding), element("p", item.implication));
  } else if (item.journal) {
    article.append(element("p", item.journal));
  }
  return article;
}

async function readJSON(path) {
  const response = await fetch(path);
  if (!response.ok) throw new Error(path);
  return response.json();
}

readJSON("briefs.json").then(items => {
  let limit = 3;
  function render() {
    brief.replaceChildren(...items.slice(0, limit).map(item => card(item, true)));
    older.hidden = limit >= items.length;
  }
  older.addEventListener("click", () => {
    limit += 6;
    render();
  });
  render();
}).catch(() => brief.replaceChildren(element("p", "The science brief is temporarily unavailable.")));

readJSON("feed.json").then(data => {
  status.textContent = data.checked ? "Last checked " + dateLabel(data.checked) : "First check pending";
  function render() {
    const query = search.value.trim().toLowerCase();
    const matches = data.items.filter(item =>
      (!topic.value || item.topic === topic.value) &&
      (item.title + " " + (item.journal || "")).toLowerCase().includes(query)
    );
    const message = data.checked ? "No publications match this view." : "Research will appear after the first daily check.";
    feed.replaceChildren(...(matches.length ? matches.map(item => card(item, false)) : [element("p", message)]));
  }
  topic.addEventListener("change", render);
  search.addEventListener("input", render);
  render();
}).catch(() => {
  status.textContent = "Research feed unavailable";
  feed.replaceChildren(element("p", "Try refreshing the page."));
});
