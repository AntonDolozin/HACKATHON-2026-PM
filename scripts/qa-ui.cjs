/* Compatibility entry point for the connected workspace regression suite. */
const runChecks = require('./qa-connected-ui.cjs');
module.exports = runChecks;
if (require.main === module) runChecks(require('node:fs/promises'), require('node:vm'), require('node:path').resolve(__dirname, '..'))
  .then(result => console.log(JSON.stringify(result, null, 2)))
  .catch(error => { console.error(error.stack); process.exitCode = 1; });
