// One shared help bubble for controls, including those rebuilt during a review.
function installTips() {
  const tip = document.getElementById("tooltip");
  const actions = {
    shuffle: "Pick a random function and show its code. This won’t start a review.",
    copy: "Copy the full ID of this version of the code so you can find it again.",
    search: "Find a function by typing its name, its file or the app it belongs to.",
    cluster: "See the functions in this app or service. Pick one to read its code.",
    select: "Show this function on the map and see the code it connects to.",
    source: "Open the whole file with the selected function highlighted.",
    explain: "See how the map finds code that might be connected to this function.",
    reviews: "See what the AI is working on, what’s waiting and what’s finished.",
    job: "See what the AI checked and any problems it found.",
    history: "Compare all reviews for this function. The number shows how many reviews are saved.",
    pause: "Let the AI finish this review, then wait before starting the next one.",
    start: "Start all waiting reviews, one at a time. The AI sends the code it reads to NVIDIA.",
    run: "Add your choice and start the whole list, including any reviews already waiting.",
    guide: "See how problems are ranked, from serious disruptions to small cleanups.",
    evidence: "Open the file at the exact line the AI pointed to.",
    export: "Save this review, its findings and the steps the AI took as a JSON file.",
    recheck: "Check whether the host has an NVIDIA key. This doesn’t send anything to NVIDIA.",
    probe: "Send a short test message to NVIDIA to check the connection. No code is sent.",
    save: "Remember this model in your browser for new reviews. Existing reviews stay as they are.",
    close: "Close this window.",
  };
  const tabs = {
    map: "Explore the code, see how it fits together and choose what to review.",
    reviews: "Manage reviews and read reports. The number counts reviews in progress or waiting.",
    findings: "See the possible problems the AI found, with the most serious ones first.",
  };
  const modes = {
    size: "Color each block by how many lines of code the function has.",
    area: "Color blocks by what they help people do, like booking tickets or paying for orders.",
    status:
      "See which functions are waiting, being checked or finished, and where the AI found problems.",
  };
  const statuses = {
    unreviewed: "The AI hasn’t reviewed this function yet.",
    queued: "This function is on the list and waiting for its turn.",
    running: "The AI is checking this function now.",
    done: "The AI finished checking this function.",
    issue: "At least one review reported a possible problem. Open Findings to see why.",
    failed: "The review didn’t finish. Open Reviews to see what happened.",
    cancelled: "Someone stopped this review before it finished.",
    interrupted: "The dashboard restarted before this review finished.",
  };
  const priorities = {
    P1: "A key task could break, many services could be affected or sales could be lost.",
    P2: "Something clearly goes wrong during normal use.",
    P3: "Something goes wrong in an unusual situation that can still affect people.",
    P4: "A small cleanup or a problem that’s very unlikely to happen.",
  };
  const relations = {
    callers: "See which functions might use this one. This helps you follow where the data came from.",
    calls: "See which functions this one might use next, even in another service.",
    similar: "Find code elsewhere that may do the same job or use the same data.",
  };
  const filters = {
    all: "Show every review, including stopped and failed ones.",
    pending: "Show only reviews that are running or waiting to start.",
    done: "Show finished reviews, including ones where the AI found no problems.",
  };
  const areasHelp = {
    Booking: "Code for booking tickets, changing trips and cancelling reservations.",
    Orders: "Code for orders, payments and vouchers.",
    Travel: "Code for trains, stations, routes and fares.",
    Services: "Code for extras like meals, luggage and notifications.",
    Platform: "Shared code for things like accounts, sign-in and app settings.",
    Interfaces: "Code for the screens and tools customers and staff use.",
  };
  function legend(el) {
    if (!el.querySelector(".swatch"))
      return "Each square represents one function, a piece of code that does a particular job.";
    if (el.querySelector(".opened"))
      return "The AI opened the file containing these functions. It may only be reviewing one of them.";
    const i = Number(el.dataset.index);
    if (mode === "area") return areasHelp[el.textContent];
    if (mode === "status") {
      const key = Object.keys(stateColors)[i];
      return key === "done"
        ? "Completed reviews for this function reported no problems."
        : statuses[key];
    }
    return "These functions have " + sizeLabels[i].replace("51+", "51 or more") + " lines of code.";
  }
  function help(el) {
    const { do: action, type, tab, mode, help, status, priority } = el.dataset;
    if (help) return help;
    if (tab) return tabs[tab];
    if (mode) return modes[mode];
    if (status) return statuses[status];
    if (priority) return priorities[priority];
    if (el.matches(".brand")) return "Go back to the code map.";
    if (el.matches("#legend > span")) return legend(el);
    if (el.matches("#progress > :not(button)"))
      return "How many functions the AI has finished checking. Each function counts once, even if reviewed twice.";
    if (el.matches("#grid"))
      return "Use the arrow keys to pick a function. Press Enter to open its file.";
    if (el.matches("#query"))
      return "Type part of a name to narrow the list. Press Enter to open the first match.";
    if (el.matches("#selectModel"))
      return "Choose which AI will handle new reviews. It runs on NVIDIA’s servers.";
    if (el.matches("#count"))
      return selected == null
        ? "Pick how many functions to review. The AI picks a random app first, then a function inside it."
        : "Review the function you picked or let the AI choose one or more at random.";
    if (el.matches("summary")) {
      if (el.parentElement.open) return "Hide these details.";
      if (el.parentElement.hasAttribute("data-issue"))
        return "See what went wrong, where it happens and how to check that a fix works.";
      if (el.parentElement.querySelector(".trace"))
        return "See how the AI followed the data through the code and where it could go wrong.";
      return el.parentElement.querySelector("#priorities")
        ? actions.guide
        : "See what the AI reads, how it looks for problems and what it sends to NVIDIA.";
    }
    switch (action) {
      case "new":
        if (state.active)
          return "Choose more code to check. Once you add it, the AI will get to it in turn.";
        if (!state.ready)
          return "Choose what you’d like the AI to check. Reviews wait until you set up NVIDIA and start the queue.";
        return "Choose what to check, then start a review or save it for later. Nothing starts with this click.";
      case "enqueue":
        return el.dataset.intent === "join"
          ? "Add your choice to the end of the list. The AI will check it when its turn comes."
          : "Save your choice for later. Go to Reviews when you’re ready to start.";
      case "cancel":
        return el.closest(".job").querySelector(".running")
          ? "Stop this review now. Other reviews can still run."
          : "Take this review off the waiting list. Other reviews stay in place.";
      case "settings":
        if (!el.matches(".model")) return "See how to connect the AI to NVIDIA so reviews can start.";
        if (state.disconnected)
          return "The dashboard lost its connection. It will try again automatically.";
        return state.ready
          ? "The green dot means an NVIDIA key is saved. Choose a model or test the connection."
          : "The yellow dot means the NVIDIA key is missing or needs attention. Open settings for help.";
      case "expand":
        return document.body.classList.contains("expanded")
          ? "Bring back the list of apps and the function details."
          : "Give the map more space by hiding the other panels.";
      case "more":
        return limit === 8
          ? "Show every app and service in this project."
          : "Show just eight apps and services.";
      case "relation":
        return relations[type];
      case "filter":
        return type === "All"
          ? "Show possible problems at every priority."
          : "Show only " + type + " issues. " + priorities[type];
      case "jobfilter":
        return filters[type];
      case "job":
        if (el.closest("dialog") && !el.matches(".entry"))
          return "Get the latest steps from this review.";
        if (el.closest("#live")) return "See which files the AI has opened and what it’s doing now.";
        if (el.closest("#targetState")) return "Open the latest review of this function.";
        if (el.closest(".job")?.querySelector(".queued"))
          return "See which function and AI model are waiting to run.";
        break;
      case "close":
        if (el.textContent === "Cancel") return "Close this window without adding a review.";
    }
    return actions[action];
  }

  function describeBlock(el) {
    const id = Number(el.dataset.fid);
    const f = F[id];
    const title = document.createElement("strong");
    title.textContent = f.name + "()";
    const info = document.createElement("small");
    const status = sense(id) || "unreviewed";
    info.textContent = [
      f.cluster,
      areaByCluster[f.cluster],
      quantity(size(f), "line"),
      stateNames[status],
      ...(status === "issue" ? ["Latest review · " + stateNames[lastById[id].state]] : []),
    ].join(" · ");
    const hint =
      selected === id
        ? "White marks the function you selected."
        : "Click to see its code and connections.";
    tip.replaceChildren(title, info, hint);
  }
  const controls =
    "button, a, input, select, summary, [data-fid], [data-help], [data-status], [data-priority], #legend > span, #progress > :not(button)";
  const target = (el) => el?.closest?.("button") || el?.closest?.(controls);
  let owner,
    timer,
    keyboard = false;
  function hide() {
    clearTimeout(timer);
    if (owner) owner.removeAttribute("aria-describedby");
    owner = null;
    tip.hidden = true;
  }
  function position(el) {
    const rect = el.getBoundingClientRect();
    const x = rect.left + (rect.width - tip.offsetWidth) / 2;
    const below = rect.bottom + 10;
    const above = rect.top - tip.offsetHeight - 10;
    const y = below + tip.offsetHeight <= innerHeight - 8 ? below : above;
    tip.style.left =
      Math.max(8, Math.min(x, document.documentElement.clientWidth - tip.offsetWidth - 8)) + "px";
    tip.style.top = Math.max(8, Math.min(y, innerHeight - tip.offsetHeight - 8)) + "px";
  }
  function show(el, delay) {
    if (el === owner) return;
    hide();
    if (!el) return;
    owner = el;
    timer = setTimeout(
      () => {
        if (!el.isConnected || !el.getClientRects().length || (dlg.open && !dlg.contains(el)))
          return hide();
        if (el.hasAttribute("data-fid")) describeBlock(el);
        else {
          const message = help(el);
          if (!message) return hide();
          tip.textContent = message;
        }
        const parent = el.closest("dialog") || document.body;
        if (tip.parentElement !== parent) parent.append(tip);
        tip.hidden = false;
        el.setAttribute("aria-describedby", tip.id);
        position(el);
      },
      el.hasAttribute("data-fid") ? 0 : delay,
    );
  }
  function hover(e) {
    if (e.pointerType !== "touch") show(target(e.target), 320);
  }
  document.addEventListener("pointerover", hover);
  document.addEventListener("pointermove", hover);
  document.addEventListener("pointerout", (e) => {
    if (owner && !owner.contains(e.relatedTarget)) hide();
  });
  document.addEventListener(
    "pointerdown",
    () => {
      keyboard = false;
      hide();
    },
    true,
  );
  document.addEventListener(
    "keydown",
    (e) => {
      keyboard = true;
      if (e.key === "Escape" && !tip.hidden) {
        e.preventDefault();
        e.stopPropagation();
      }
      hide();
    },
    true,
  );
  document.addEventListener("focusin", (e) => {
    if (keyboard) show(e.target.id === "grid" ? e.target : target(e.target), 100);
  });
  document.addEventListener("focusout", hide);
  document.addEventListener("click", hide, true);
  document.addEventListener("scroll", hide, true);
  window.addEventListener("resize", hide);
  window.addEventListener("blur", hide);
  dlg.addEventListener("close", hide);
  // If a live update replaces a row, its tip should disappear along with it.
  new MutationObserver(() => {
    if (owner && !owner.isConnected) hide();
  }).observe(document.body, { childList: true, subtree: true });
}
