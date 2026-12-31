// Runs the planner, the same Python package the tests use, away from the page.
const PYODIDE = "https://cdn.jsdelivr.net/pyodide/v314.0.8/full/";

async function start() {
  const { loadPyodide } = await import(PYODIDE + "pyodide.mjs");
  const python = await loadPyodide({ indexURL: PYODIDE });
  const packed = await fetch("py/vanplanner.zip");
  if (!packed.ok) throw new Error("the planner package is missing");
  python.unpackArchive(await packed.arrayBuffer(), "zip");
  return python.pyimport("vanplanner.web");
}

const planner = start();
planner.then(
  () => postMessage({ ready: true }),
  (error) => postMessage({ ready: false, error: String(error.message || error) }),
);

onmessage = async ({ data: { id, call, args } }) => {
  try {
    const web = await planner;
    postMessage({ id, result: JSON.parse(web[call](...args)) });
  } catch (error) {
    // A Python error arrives with its traceback; the last line is the message.
    const lines = String(error.message || error).trim().split("\n");
    postMessage({ id, error: lines[lines.length - 1].replace(/^\w+Error: /, "") });
  }
};
