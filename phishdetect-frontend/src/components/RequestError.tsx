export function RequestError({ message, retry }: { message: string; retry?: () => void }) {
  return <div role="alert" className="panel p-4 mb-4 border-danger/30">
    <p className="text-sm text-danger">{message}</p>
    {retry && <button onClick={retry} className="btn-secondary mt-3">Thử lại</button>}
  </div>;
}
