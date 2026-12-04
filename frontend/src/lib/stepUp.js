let handler = null;
export const setStepUpHandler = (fn) => { handler = fn; };
export const askStepUpCode = () => (handler ? handler() : Promise.reject(new Error("no handler")));
