import { Download, Upload } from 'lucide-react'
import { useRef, useState } from 'react'
import { post, remove, templateUrl } from '#api'
import { useApp } from '../App.jsx'
import { billions, moment } from '../format.js'

const SHOWN = 100

/** Nhập danh sách khách hàng từ file. Luôn cho xem dòng nào dùng được, dòng nào sai trước khi thay danh sách cũ. */
export default function CustomerFile() {
  const { state, setState } = useApp()
  const { count, time } = state.customers
  const input = useRef(null)
  const [file, setFile] = useState(null)
  const [found, setFound] = useState(null)
  const [error, setError] = useState('')

  const act = async (call, done) => {
    setError('')
    setFound(null)
    try {
      done(await call())
    } catch (e) {
      setError(e.message)
    }
  }
  const send = (chosen, save) => {
    const form = new FormData()
    form.append('file', chosen)
    form.append('save', save)
    return post('/api/customers', form)
  }

  return (
    <section>
      <h2>Khách hàng của bạn</h2>
      <p>Nhập danh sách khách hàng doanh nghiệp để xem ai chịu tác động khi giá đổi. Danh sách được Windows mã hoá và chỉ lưu trên máy này.</p>
      <input ref={input} type="file" accept=".csv,.xlsx" hidden onChange={(e) => {
        const chosen = e.target.files[0]
        e.target.value = ''
        if (chosen) {
          setFile(chosen)
          act(() => send(chosen, false), setFound)
        }
      }} />
      <p className="tools">
        <button className="soft" onClick={() => input.current.click()}><Upload size={16} />Chọn file Excel hoặc CSV</button>
        <a className="soft" href={templateUrl} download><Download size={16} />Tải file mẫu</a>
        {count > 0 && <button className="soft" onClick={() => act(() => remove('/api/customers'), setState)}>Xoá danh sách</button>}
      </p>
      <p className="quiet">Cột bắt buộc: Tên doanh nghiệp, Mặt hàng, Vai trò. Không bắt buộc: Mã số thuế, Ngành, Dư nợ.</p>
      {count > 0 && <p className="quiet">Đang dùng {count.toLocaleString('vi-VN')} khách hàng, nhập lúc {moment(time)}.</p>}
      {error && <p className="bad" role="alert">{error}</p>}
      {found && (
        <div className="preview" role="status">
          {found.rows > 0 ? (
            <>
              <p><b>Đọc được {found.count.toLocaleString('vi-VN')} khách hàng</b> trong {found.rows.toLocaleString('vi-VN')} dòng. {found.commodities.map(([name, n]) => `${name}: ${n}`).join(', ')}.</p>
              <p>{found.largest ? `Dư nợ lớn nhất là ${billions(found.largest.debt)}, của ${found.largest.name}. Số này sai thì kiểm tra đơn vị ghi ở tên cột.` : 'File không có dư nợ. Bạn vẫn nhập được.'}</p>
            </>
          ) : <p><b>Chưa có dòng nào dùng được.</b> Sửa các dòng dưới đây rồi chọn lại file.</p>}
          {found.ignored.length > 0 && <p>App không dùng các cột: {found.ignored.join(', ')}.</p>}
          <Rows title="dòng không nhập được" items={found.errors}>Mặt hàng app đang có: {state.commodities.map((c) => c.name).join(', ')}.</Rows>
          <Rows title="ô bị bỏ trống vì không đọc được" items={found.notes}>Các dòng này vẫn được nhập.</Rows>
          {count > 0 && found.rows > 0 && <p>File này sẽ thay danh sách {count.toLocaleString('vi-VN')} khách hàng đang dùng.</p>}
          {found.rows > 0 && <button className="solid" onClick={() => act(() => send(file, true), setState)}>Nhập {found.count.toLocaleString('vi-VN')} khách hàng</button>}
        </div>
      )}
    </section>
  )
}

function Rows({ title, items, children }) {
  if (!items.length) return null
  return (
    <div className="rows">
      <p className="bad"><b>{items.length.toLocaleString('vi-VN')} {title}</b></p>
      <ul>{items.slice(0, SHOWN).map((r, i) => <li key={i}>Dòng {r.row}: {r.text}</li>)}</ul>
      {items.length > SHOWN && <p className="quiet">Còn {items.length - SHOWN} dòng nữa chưa hiện ở đây.</p>}
      <p className="quiet">{children}</p>
    </div>
  )
}
