// Enregistrement des PDF : téléchargement normal, ou capture (export ZIP de tous les documents).
let sink = null;
export const setPdfSink = (fn) => { sink = fn; };
export const saveDoc = (d, name) => (sink ? sink(name, d.output("blob")) : d.save(name));
