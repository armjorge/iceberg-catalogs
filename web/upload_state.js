(function (root) {
  const DONE = new Set(["loaded", "already_loaded"]);

  function keptFilesAfterLoad(files, results) {
    return (files || []).filter((file, index) => {
      const status = results && results[index] ? results[index].status : "";
      return !DONE.has(status);
    });
  }

  function failedResultsAfterLoad(results) {
    return (results || []).filter((item) => !DONE.has(item.status));
  }

  function loadButtonLabel(count) {
    return count === 1 ? "Load 1 file" : "Load " + count + " files";
  }

  function keepFilesQuestion(count, dataset) {
    return "Keep these " + count + " files for " + dataset + "?";
  }

  function loadConfirmMessage(dataset, names) {
    return "Load these files into " + dataset + "?\n" + (names || []).join("\n");
  }

  const api = {
    keptFilesAfterLoad,
    failedResultsAfterLoad,
    loadButtonLabel,
    keepFilesQuestion,
    loadConfirmMessage,
  };
  root.UploadState = api;
  if (typeof module !== "undefined" && module.exports) module.exports = api;
})(typeof window !== "undefined" ? window : globalThis);
