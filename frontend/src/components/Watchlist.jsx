import { useEffect, useState } from 'react'
import api, { getErrorMessage } from '../api'

const STORAGE_KEY = 'active_watchlist_id'

export default function Watchlist({ onResearchStarted }) {
  const [lists, setLists] = useState([])
  const [activeId, setActiveId] = useState(() => {
    const saved = localStorage.getItem(STORAGE_KEY)
    return saved ? Number(saved) : null
  })
  const [items, setItems] = useState([])
  const [ticker, setTicker] = useState('')
  const [newListName, setNewListName] = useState('')
  const [showNewForm, setShowNewForm] = useState(false)
  const [renaming, setRenaming] = useState(false)
  const [renameText, setRenameText] = useState('')
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [loading, setLoading] = useState(true)
  const [adding, setAdding] = useState(false)

  async function loadLists(preferredId = activeId) {
    const res = await api.get('/watchlist/lists')
    const fetched = res.data
    setLists(fetched)
    if (fetched.length === 0) {
      setActiveId(null)
      return null
    }
    const match = fetched.find((l) => l.watchlist_id === preferredId)
    const chosen = match ? match.watchlist_id : fetched[0].watchlist_id
    setActiveId(chosen)
    localStorage.setItem(STORAGE_KEY, String(chosen))
    return chosen
  }

  async function loadItems(listId) {
    if (!listId) {
      setItems([])
      return
    }
    const res = await api.get('/watchlist', { params: { watchlist_id: listId } })
    setItems(res.data)
  }

  useEffect(() => {
    let cancelled = false
    async function init() {
      try {
        const chosen = await loadLists()
        if (!cancelled && chosen) {
          await loadItems(chosen)
        }
      } catch (err) {
        if (!cancelled) setError(getErrorMessage(err))
      } finally {
        if (!cancelled) setLoading(false)
      }
    }
    init()
    return () => {
      cancelled = true
    }
  }, [])

  async function selectList(id) {
    setError('')
    setNotice('')
    setRenaming(false)
    setActiveId(id)
    localStorage.setItem(STORAGE_KEY, String(id))
    try {
      await loadItems(id)
    } catch (err) {
      setError(getErrorMessage(err))
    }
  }

  async function handleCreateList(e) {
    e.preventDefault()
    setError('')
    setNotice('')
    if (!newListName.trim()) return
    try {
      const res = await api.post('/watchlist/lists', { name: newListName.trim() })
      const created = res.data
      setNewListName('')
      setShowNewForm(false)
      await loadLists(created.watchlist_id)
      await loadItems(created.watchlist_id)
    } catch (err) {
      setError(getErrorMessage(err))
    }
  }

  async function handleRenameList(e) {
    e.preventDefault()
    setError('')
    setNotice('')
    if (!renameText.trim() || !activeId) return
    try {
      await api.patch(`/watchlist/lists/${activeId}`, { name: renameText.trim() })
      setRenaming(false)
      await loadLists(activeId)
    } catch (err) {
      setError(getErrorMessage(err))
    }
  }

  async function handleDeleteList() {
    if (!activeId || lists.length <= 1) return
    setError('')
    setNotice('')
    try {
      await api.delete(`/watchlist/lists/${activeId}`)
      const nextId = await loadLists(null)
      await loadItems(nextId)
    } catch (err) {
      setError(getErrorMessage(err))
    }
  }

  async function handleAdd(e) {
    e.preventDefault()
    setError('')
    setNotice('')
    if (!ticker.trim() || !activeId) return
    setAdding(true)
    try {
      const res = await api.post('/watchlist', { ticker, watchlist_id: activeId })
      setItems([res.data, ...items])
      setTicker('')
      await loadLists(activeId)
    } catch (err) {
      setError(getErrorMessage(err))
    } finally {
      setAdding(false)
    }
  }

  async function handleMove(savedStockId, targetListId) {
    if (!targetListId || targetListId === activeId) return
    setError('')
    setNotice('')
    try {
      await api.patch(`/watchlist/${savedStockId}`, { watchlist_id: Number(targetListId) })
      setItems(items.filter((item) => item.saved_stock_id !== savedStockId))
      const target = lists.find((l) => l.watchlist_id === Number(targetListId))
      setNotice(`Moved to "${target ? target.name : 'watchlist'}"`)
      await loadLists(activeId)
    } catch (err) {
      setError(getErrorMessage(err))
    }
  }

  async function handleRemove(id) {
    setError('')
    setNotice('')
    try {
      await api.delete(`/watchlist/${id}`)
      setItems(items.filter((item) => item.saved_stock_id !== id))
      await loadLists(activeId)
    } catch (err) {
      setError(getErrorMessage(err))
    }
  }

  async function handleResearch(tickerSymbol) {
    setError('')
    setNotice('')
    try {
      await api.post('/research', { ticker: tickerSymbol })
      setNotice(`Research task created for ${tickerSymbol}`)
      if (onResearchStarted) onResearchStarted()
    } catch (err) {
      setError(getErrorMessage(err))
    }
  }

  const activeList = lists.find((l) => l.watchlist_id === activeId)
  const otherLists = lists.filter((l) => l.watchlist_id !== activeId)

  return (
    <div className="rounded-xl bg-slate-800 p-6">
      <div className="flex items-center justify-between gap-2">
        <h2 className="text-lg font-semibold text-emerald-400">Watchlists</h2>
        <button
          type="button"
          onClick={() => {
            setShowNewForm((s) => !s)
            setError('')
          }}
          className="rounded-md border border-slate-600 px-2 py-1 text-xs text-slate-200 hover:bg-slate-700"
        >
          {showNewForm ? 'Cancel' : '+ New'}
        </button>
      </div>

      {showNewForm && (
        <form onSubmit={handleCreateList} className="mt-3 flex gap-2">
          <input
            value={newListName}
            onChange={(e) => setNewListName(e.target.value)}
            placeholder="List name, e.g. Tech"
            maxLength={60}
            className="flex-1 min-w-0 rounded-lg bg-slate-900 border border-slate-600 px-3 py-1.5 text-sm text-slate-100 focus:outline-none focus:border-emerald-400"
          />
          <button
            type="submit"
            className="rounded-lg bg-emerald-500 px-3 py-1.5 text-xs font-semibold text-slate-900 hover:bg-emerald-400"
          >
            Create
          </button>
        </form>
      )}

      {lists.length > 0 && (
        <div className="mt-3 flex flex-wrap gap-1.5">
          {lists.map((l) => (
            <button
              key={l.watchlist_id}
              type="button"
              onClick={() => selectList(l.watchlist_id)}
              className={`rounded-md px-2.5 py-1 text-xs transition ${
                l.watchlist_id === activeId
                  ? 'bg-emerald-500 text-slate-900 font-semibold'
                  : 'bg-slate-900 text-slate-300 border border-slate-700 hover:bg-slate-700'
              }`}
            >
              {l.name} ({l.item_count})
            </button>
          ))}
        </div>
      )}

      {activeList && (
        <div className="mt-3 flex items-center justify-between gap-2 text-xs text-slate-400">
          {renaming ? (
            <form onSubmit={handleRenameList} className="flex flex-1 gap-2">
              <input
                value={renameText}
                onChange={(e) => setRenameText(e.target.value)}
                maxLength={60}
                className="flex-1 min-w-0 rounded-md bg-slate-900 border border-slate-600 px-2 py-1 text-xs text-slate-100 focus:outline-none focus:border-emerald-400"
              />
              <button
                type="submit"
                className="rounded-md bg-emerald-500 px-2 py-1 font-semibold text-slate-900"
              >
                Save
              </button>
              <button
                type="button"
                onClick={() => setRenaming(false)}
                className="rounded-md border border-slate-600 px-2 py-1"
              >
                Cancel
              </button>
            </form>
          ) : (
            <>
              <span className="truncate font-medium text-slate-300">{activeList.name}</span>
              <div className="flex gap-2 shrink-0">
                <button
                  type="button"
                  onClick={() => {
                    setRenameText(activeList.name)
                    setRenaming(true)
                  }}
                  className="hover:text-slate-200"
                >
                  Rename
                </button>
                {lists.length > 1 && (
                  <button
                    type="button"
                    onClick={handleDeleteList}
                    className="text-red-400 hover:text-red-300"
                  >
                    Delete list
                  </button>
                )}
              </div>
            </>
          )}
        </div>
      )}

      <form onSubmit={handleAdd} className="mt-3 flex gap-2">
        <input
          value={ticker}
          onChange={(e) => setTicker(e.target.value)}
          placeholder="Ticker, e.g. AAPL"
          className="flex-1 min-w-0 rounded-lg bg-slate-900 border border-slate-600 px-3 py-2 text-slate-100 focus:outline-none focus:border-emerald-400"
        />
        <button
          type="submit"
          disabled={adding || !activeId}
          className="rounded-lg bg-emerald-500 px-4 py-2 font-semibold text-slate-900 hover:bg-emerald-400 disabled:opacity-60"
        >
          Add
        </button>
      </form>

      {error && (
        <p className="mt-3 rounded-lg bg-red-500/10 border border-red-500/40 px-3 py-2 text-sm text-red-300">
          {error}
        </p>
      )}
      {notice && (
        <p className="mt-3 rounded-lg bg-emerald-500/10 border border-emerald-500/40 px-3 py-2 text-sm text-emerald-300">
          {notice}
        </p>
      )}

      <ul className="mt-4 space-y-2">
        {loading && <li className="text-slate-500 text-sm">Loading...</li>}
        {!loading && items.length === 0 && (
          <li className="text-slate-500 text-sm">No saved stocks in this list yet. Add one above.</li>
        )}
        {items.map((item) => (
          <li
            key={item.saved_stock_id}
            className="flex flex-wrap items-center justify-between gap-2 rounded-lg bg-slate-900 px-3 py-2"
          >
            <span className="font-semibold">{item.ticker}</span>
            <div className="flex flex-wrap items-center gap-1.5">
              {otherLists.length > 0 && (
                <select
                  aria-label={`Move ${item.ticker}`}
                  defaultValue=""
                  onChange={(e) => {
                    if (e.target.value) handleMove(item.saved_stock_id, e.target.value)
                    e.target.value = ''
                  }}
                  className="rounded-md bg-slate-800 border border-slate-600 px-1.5 py-1 text-xs text-slate-300 focus:outline-none"
                >
                  <option value="" disabled>
                    Move to...
                  </option>
                  {otherLists.map((l) => (
                    <option key={l.watchlist_id} value={l.watchlist_id}>
                      {l.name}
                    </option>
                  ))}
                </select>
              )}
              <button
                onClick={() => handleResearch(item.ticker)}
                className="rounded-md bg-emerald-500 px-2 py-1 text-xs font-semibold text-slate-900 hover:bg-emerald-400"
              >
                Research
              </button>
              <button
                onClick={() => handleRemove(item.saved_stock_id)}
                className="rounded-md border border-slate-600 px-2 py-1 text-xs hover:bg-slate-800"
              >
                Remove
              </button>
            </div>
          </li>
        ))}
      </ul>
    </div>
  )
}
