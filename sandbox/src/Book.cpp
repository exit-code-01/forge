// sandbox/src/Book.cpp: state, input and the list pages. The map is in BookMap.cpp.
#include "Book.hpp"

#include "GameUi.hpp"

#include <algorithm>
#include <cctype>
#include <cmath>

namespace sandbox {

namespace {

std::string upper(std::string s) {
    for (char& c : s) {
        c = static_cast<char>(std::toupper(static_cast<unsigned char>(c)));
    }
    return s;
}

bool ascii(const std::string& s) {
    return std::all_of(s.begin(), s.end(),
                       [](char c) { return static_cast<unsigned char>(c) < 128; });
}

void chop(std::string& s) { // one character (UTF-8) off the end
    while (!s.empty() && (static_cast<unsigned char>(s.back()) & 0xC0) == 0x80) {
        s.pop_back();
    }
    if (!s.empty()) {
        s.pop_back();
    }
}

constexpr float kRow = 28.0f;
constexpr float kGroup = 30.0f;

constexpr const char* kPlaces[6] = {"EYES", "ARM", "SKIN", "VOICE", "HEART", "LEGS"};

int placeOf(const std::string& group) {
    const std::string g = upper(group);
    const char* starts[6] = {"EYE", "ARM", "SKIN", "VOICE", "HEART", "LEG"};
    for (int i = 0; i < 6; ++i) {
        if (g.rfind(starts[i], 0) == 0) {
            return i;
        }
    }
    return g.rfind("HAND", 0) == 0 ? 1 : -1;
}

bool fittedRow(const forge::BookView::Row& r) {
    const std::string v = upper(r.value);
    return r.fitted || v == "FITTED" || v == "ON" || v == "WORN";
}

} // namespace

// ---------------------------------------------------------------- state

bool Book::open(const std::string& page) {
    if (m_open) {
        if (!page.empty() && page != m_page) {
            turnTo(page);
        }
        return true;
    }
    if (!m_script.bookMay()) {
        return false;
    }
    if (!page.empty()) {
        m_page = page;
    }
    m_open = true;
    m_openT = 0.0f;
    m_pageT = 0.0f;
    m_drawT = 0.0f;
    m_follow = true;
    m_dragging = false;
    m_shownSheet.clear();
    if (!refresh()) {
        return false;
    }
    if (onPageSound) {
        onPageSound();
    }
    return true;
}

bool Book::refresh() {
    for (int attempt = 0; attempt < 2; ++attempt) {
        auto view = m_script.bookView(m_page);
        if (!view) {
            close();
            return false;
        }
        m_view = std::move(*view);
        if (m_view.pages.empty() ||
            std::find(m_view.pages.begin(), m_view.pages.end(), m_page) != m_view.pages.end()) {
            break;
        }
        m_page = m_view.pages.front(); // that tab is not there now (no capsule)
    }
    if (m_page == "store") {
        if (storeColumn(m_column).empty() && !storeColumn(1 - m_column).empty()) {
            m_column = 1 - m_column;
            m_index = 0;
        }
        const int n = static_cast<int>(storeColumn(m_column).size());
        m_index = std::clamp(m_index, 0, std::max(n - 1, 0));
    } else if (m_page != "map") {
        std::string& id = m_selected[m_page];
        const bool there = std::any_of(m_view.rows.begin(), m_view.rows.end(),
                                       [&](const auto& r) { return r.id == id; });
        if (!there) {
            id = m_view.rows.empty() ? std::string{} : m_view.rows.front().id;
            for (const auto& r : m_view.rows) { // the journal opens at what is followed
                if (m_page == "journal" && r.mark == "blue") {
                    id = r.id;
                }
            }
        }
    }
    return true;
}

void Book::turnTo(const std::string& page) {
    m_page = page;
    m_pageT = 0.0f;
    m_drawT = 0.0f;
    m_follow = true;
    m_dragging = false;
    m_shownSheet.clear();
    m_scroll[0] = m_scroll[1] = 0.0f;
    if (refresh() && onPageSound) {
        onPageSound();
    }
}

void Book::act(const std::string& action, const std::string& id) {
    const auto result = m_script.bookAct(action, id);
    if (!result || *result == "close") {
        close();
        return;
    }
    m_follow = true;
    (void)refresh();
}

void Book::step(int by) {
    const auto& pages = m_view.pages;
    if (pages.size() < 2) {
        return;
    }
    const auto at = std::find(pages.begin(), pages.end(), m_page);
    const int n = static_cast<int>(pages.size());
    const int i = at == pages.end() ? 0 : static_cast<int>(at - pages.begin());
    turnTo(pages[static_cast<size_t>((i + by + n) % n)]);
}

std::vector<int> Book::storeColumn(int column) const {
    std::vector<int> out;
    for (size_t i = 0; i < m_view.rows.size(); ++i) {
        const bool stored = upper(m_view.rows[i].group).find("STORE") != std::string::npos;
        if (stored == (column == 1)) {
            out.push_back(static_cast<int>(i));
        }
    }
    return out;
}

std::string Book::selectedId() const {
    if (m_page == "store") {
        const auto rows = storeColumn(m_column);
        return m_index < static_cast<int>(rows.size())
                   ? m_view.rows[static_cast<size_t>(rows[static_cast<size_t>(m_index)])].id
                   : std::string{};
    }
    const auto it = m_selected.find(m_page);
    return it == m_selected.end() ? std::string{} : it->second;
}

const forge::BookView::Detail* Book::detail(const std::string& id) const {
    const auto it = m_view.details.find(id);
    return it == m_view.details.end() ? nullptr : &it->second;
}

void Book::move(int by) {
    m_follow = true;
    if (m_page == "store") {
        const int n = static_cast<int>(storeColumn(m_column).size());
        m_index = std::clamp(m_index + by, 0, std::max(n - 1, 0));
        return;
    }
    const int n = static_cast<int>(m_view.rows.size());
    if (n == 0) {
        return;
    }
    std::string& id = m_selected[m_page];
    int at = 0;
    for (int i = 0; i < n; ++i) {
        if (m_view.rows[static_cast<size_t>(i)].id == id) {
            at = i;
        }
    }
    id = m_view.rows[static_cast<size_t>(std::clamp(at + by, 0, n - 1))].id;
}

void Book::key(const std::string& name) {
    if (!m_open) {
        return;
    }
    const bool map = m_page == "map";
    if (name == "esc" || (name == "m" && map)) {
        close();
    } else if (name == "m") {
        turnTo("map");
    } else if (name == "j") {
        if (m_page == "journal") {
            close();
        } else {
            turnTo("journal");
        }
    } else if (name == "i") {
        if (m_page != "things") {
            turnTo("things");
        }
    } else if (name == "tab" || name == "e") {
        step(1);
    } else if (name == "q") {
        step(-1);
    } else if (name == "up" || name == "down") {
        if (map) {
            const auto s = m_sheets.find(m_view.sheet);
            if (s != m_sheets.end()) {
                zoomAt(s->second, m_mapRect,
                       {m_mapRect.x + m_mapRect.w * 0.5f, m_mapRect.y + m_mapRect.h * 0.5f},
                       name == "up" ? 1.3f : 1.0f / 1.3f);
            }
        } else {
            move(name == "up" ? -1 : 1);
        }
    } else if (name == "left" || name == "right") {
        const int by = name == "left" ? -1 : 1;
        if (map) {
            const int n = static_cast<int>(m_view.sheets.size());
            for (int i = 0; i < n && n > 1; ++i) {
                if (m_view.sheets[static_cast<size_t>(i)].id == m_view.sheet) {
                    act("sheet", m_view.sheets[static_cast<size_t>((i + by + n) % n)].id);
                    break;
                }
            }
        } else if (m_page == "store" && !storeColumn(by < 0 ? 0 : 1).empty()) {
            m_column = by < 0 ? 0 : 1;
            move(0);
        }
    } else if (name == "enter" || name == "shift_enter") {
        const std::string id = selectedId();
        if (id.empty()) {
            return;
        }
        if (m_page == "store") {
            act(name == "enter" ? "use" : "use_all", id);
        } else if (const auto* d = detail(id);
                   d != nullptr && !d->action.empty() && d->blocked.empty()) {
            act("use", id);
        }
    } else if (map && (name == "p" || name == "space" || name == "wheel_in" ||
                       name == "wheel_out")) {
        const auto s = m_sheets.find(m_view.sheet);
        if (s == m_sheets.end() || m_mapRect.w <= 0.0f) {
            return;
        }
        Sheet& sheet = s->second;
        ImVec2 at = ImGui::GetIO().MousePos;
        const ImVec2 middle{m_mapRect.x + m_mapRect.w * 0.5f, m_mapRect.y + m_mapRect.h * 0.5f};
        if (!m_mapRect.has(at)) {
            at = middle;
        }
        if (name == "space") {
            if (m_view.you) {
                sheet.centre = sheet.flat(m_view.you->x, m_view.you->z);
            }
        } else if (name == "p") {
            const ImVec2 size = sheet.size();
            const float scale =
                std::min(m_mapRect.w / size.x, m_mapRect.h / size.y) * 0.94f * sheet.zoom;
            const ImVec2 flat{sheet.centre.x + (at.x - middle.x) / scale,
                              sheet.centre.y + (at.y - middle.y) / scale};
            if (flat.x >= 0.0f && flat.y >= 0.0f && flat.x <= size.x && flat.y <= size.y) {
                const ImVec2 w = sheet.world(flat);
                char id[48];
                snprintf(id, sizeof id, "%.1f,%.1f", static_cast<double>(w.x),
                         static_cast<double>(w.y));
                act("pin", id);
            }
        } else {
            zoomAt(sheet, m_mapRect, at, name == "wheel_in" ? 1.25f : 0.8f);
        }
    }
}

// ---------------------------------------------------------------- words

ImU32 Book::ink(int r, int g, int b, float a) const {
    return IM_COL32(r, g, b, static_cast<int>(std::clamp(a * m_alpha, 0.0f, 1.0f) * 255.0f));
}

float Book::width(ImFont* f, float size, const std::string& s, float gap) const {
    ImFont* font = f != nullptr ? f : ImGui::GetFont();
    float w = font->CalcTextSizeA(size, FLT_MAX, 0.0f, s.c_str()).x;
    if (gap != 0.0f && ascii(s)) {
        w += gap * static_cast<float>(s.size());
    }
    return w;
}

void Book::put(ImDrawList* d, ImFont* f, float size, ImVec2 at, ImU32 colour,
               const std::string& s, float gap) const {
    ImFont* font = f != nullptr ? f : ImGui::GetFont();
    if (gap == 0.0f || !ascii(s)) {
        d->AddText(font, size, at, colour, s.c_str());
        return;
    }
    for (const char c : s) {
        const char one[2] = {c, '\0'};
        d->AddText(font, size, at, colour, one);
        at.x += font->CalcTextSizeA(size, FLT_MAX, 0.0f, one).x + gap;
    }
}

float Book::fitted(ImDrawList* d, ImFont* f, float size, float least, ImVec2 at, float most,
                   ImU32 colour, const std::string& s, float gap, float align) const {
    std::string text = s;
    float at_size = size;
    while (at_size > least && width(f, at_size, text, gap) > most) {
        at_size = std::max(at_size - 0.5f, least);
    }
    if (width(f, at_size, text, gap) > most) {
        while (!text.empty() && width(f, at_size, text + "...", gap) > most) {
            chop(text);
        }
        text += "...";
    }
    const float w = width(f, at_size, text, gap);
    put(d, f, at_size, {at.x - w * align, at.y + (size - at_size) * 0.6f}, colour, text, gap);
    return w;
}

std::vector<std::string> Book::wrap(ImFont* f, float size, const std::string& s,
                                    float most) const {
    std::vector<std::string> rows{""};
    std::string word;
    const auto place = [&]() {
        if (word.empty()) {
            return;
        }
        const std::string longer = rows.back().empty() ? word : rows.back() + " " + word;
        if (width(f, size, longer) <= most) {
            rows.back() = longer;
        } else {
            if (!rows.back().empty()) {
                rows.emplace_back();
            }
            while (width(f, size, word) > most && word.size() > 1) { // a word wider than a row
                std::string head = word;
                while (head.size() > 1 && width(f, size, head) > most) {
                    chop(head);
                }
                rows.back() = head;
                rows.emplace_back();
                word.erase(0, head.size());
            }
            rows.back() = word;
        }
        word.clear();
    };
    for (const char c : s) {
        if (c == ' ' || c == '\n' || c == '\t' || c == '\r') {
            place();
            if (c == '\n') {
                rows.emplace_back();
            }
        } else {
            word += c;
        }
    }
    place();
    return rows;
}

float Book::paragraph(ImDrawList* d, ImFont* f, float size, float least, const Rect& box,
                      ImU32 colour, const std::string& s, bool centred) const {
    if (s.empty() || box.h <= 0.0f) {
        return 0.0f;
    }
    float at = size;
    std::vector<std::string> rows = wrap(f, at, s, box.w);
    while (at > least && static_cast<float>(rows.size()) * at * 1.45f > box.h) {
        at = std::max(at - 0.5f, least);
        rows = wrap(f, at, s, box.w);
    }
    const float pitch = at * 1.45f;
    const auto most = static_cast<size_t>(std::max(box.h / pitch, 1.0f));
    if (rows.size() > most) {
        rows.resize(most);
        while (!rows.back().empty() && width(f, at, rows.back() + "...") > box.w) {
            chop(rows.back());
        }
        rows.back() += "...";
    }
    float y = box.y;
    for (const std::string& r : rows) {
        const float x = centred ? box.x + (box.w - width(f, at, r)) * 0.5f : box.x;
        put(d, f, at, {x, y}, colour, r);
        y += pitch;
    }
    return y - box.y;
}

// ---------------------------------------------------------------- drawing

void Book::glass(ImDrawList* d, const Rect& r, float bright) const {
    const ImVec2 a{r.x, r.y};
    const ImVec2 b{r.x + r.w, r.y + r.h};
    d->AddRectFilled(a, b, ink(1, 2, 4, 0.66f), 2.0f);
    d->AddRectFilledMultiColor(a, {b.x, r.y + std::min(r.h, 90.0f)}, ink(90, 160, 255, 0.012f),
                               ink(90, 160, 255, 0.012f), ink(90, 160, 255, 0.0f),
                               ink(90, 160, 255, 0.0f));
    d->AddRect(a, b, ink(170, 205, 255, 0.11f * bright), 2.0f, 0, 1.0f);
    // the projector's corners
    const float n = 11.0f;
    const ImU32 c = ink(190, 220, 255, 0.55f * bright);
    const ImVec2 corner[4] = {a, {b.x, a.y}, b, {a.x, b.y}};
    const ImVec2 way[4] = {{1, 1}, {-1, 1}, {-1, -1}, {1, -1}};
    for (int i = 0; i < 4; ++i) {
        d->AddLine(corner[i], {corner[i].x + way[i].x * n, corner[i].y}, c, 1.0f);
        d->AddLine(corner[i], {corner[i].x, corner[i].y + way[i].y * n}, c, 1.0f);
    }
}

void Book::header(ImDrawList* d, const Rect& r) {
    const ImGuiIO& io = ImGui::GetIO();
    // the wallet first: the tabs take what is left
    float right = r.x + r.w;
    for (auto it = m_view.wallet.rbegin(); it != m_view.wallet.rend(); ++it) {
        const std::string of = " / " + std::to_string(it->of);
        const std::string have = std::to_string(it->have);
        const std::string name = upper(it->name);
        const bool full = it->of > 0 && it->have >= it->of;
        right -= width(m_ui.regular(), 13.0f, of);
        put(d, m_ui.regular(), 13.0f, {right, r.y + 4.0f}, ink(200, 222, 250, 0.45f), of);
        right -= width(m_ui.semibold(), 17.0f, have);
        put(d, m_ui.semibold(), 17.0f, {right, r.y + 0.5f},
            full ? ink(140, 208, 255, 1.0f) : ink(238, 245, 255, 0.95f), have);
        right -= width(m_ui.semibold(), 10.0f, name, 1.6f) + 7.0f;
        put(d, m_ui.semibold(), 10.0f, {right, r.y + 6.0f}, ink(190, 214, 245, 0.55f), name,
            1.6f);
        right -= 22.0f;
    }
    float x = r.x;
    for (const std::string& p : m_view.pages) {
        const std::string name = upper(p);
        const float w = width(m_ui.semibold(), 13.0f, name, 3.0f);
        const Rect hit{x - 10.0f, r.y - 8.0f, w + 17.0f, 34.0f};
        const bool on = p == m_page;
        const bool over = hit.has(io.MousePos);
        put(d, m_ui.semibold(), 13.0f, {x, r.y + 3.0f},
            ink(232, 242, 255, on ? 1.0f : over ? 0.80f : 0.42f), name, 3.0f);
        if (on) {
            d->AddRectFilled({x, r.y + 27.0f}, {x + w - 3.0f, r.y + 29.0f},
                             ink(89, 173, 255, 1.0f));
        }
        if (over && !on && ImGui::IsMouseClicked(0)) {
            turnTo(p);
            return;
        }
        x += w + 28.0f;
    }
    const float mid = r.x + r.w * 0.5f;
    const float y = r.y + 29.0f;
    d->AddRectFilledMultiColor({r.x - 24.0f, y}, {mid, y + 1.0f}, ink(170, 205, 255, 0.0f),
                               ink(170, 205, 255, 0.22f), ink(170, 205, 255, 0.22f),
                               ink(170, 205, 255, 0.0f));
    d->AddRectFilledMultiColor({mid, y}, {r.x + r.w + 24.0f, y + 1.0f},
                               ink(170, 205, 255, 0.22f), ink(170, 205, 255, 0.0f),
                               ink(170, 205, 255, 0.0f), ink(170, 205, 255, 0.22f));
}

void Book::footer(ImDrawList* d, const Rect& r, const std::vector<Key>& keys) {
    // Keys with what they do, the Xbox name quietly after; closer together if need be.
    float scale = 1.0f;
    const auto lay = [&](bool drawIt) {
        float x = r.x;
        for (const Key& k : keys) {
            std::string list = k.keys;
            size_t from = 0;
            while (from <= list.size()) {
                size_t to = list.find('|', from);
                to = to == std::string::npos ? list.size() : to;
                const std::string cap = list.substr(from, to - from);
                const float size = 10.5f * scale;
                const float w = std::max(width(m_ui.semibold(), size, cap) + 10.0f, size + 6.0f);
                if (drawIt) {
                    m_ui.keyCap(d, {x, r.y}, size, cap, 0.75f * m_alpha);
                }
                x += w + 3.0f;
                from = to + 1;
            }
            x += 4.0f * scale;
            if (drawIt) {
                put(d, m_ui.regular(), 13.0f * scale, {x, r.y + 0.6f},
                    ink(226, 238, 255, 0.72f), k.what);
            }
            x += width(m_ui.regular(), 13.0f * scale, k.what) + 6.0f * scale;
            if (drawIt) {
                put(d, m_ui.semibold(), 9.5f * scale, {x, r.y + 3.0f},
                    ink(190, 214, 245, 0.34f), k.pad);
            }
            x += width(m_ui.semibold(), 9.5f * scale, k.pad) + 20.0f * scale;
        }
        return x - r.x - 20.0f * scale;
    };
    const float whole = lay(false);
    if (whole > r.w) {
        scale = std::max(r.w / whole, 0.75f);
    }
    lay(true);
}

void Book::list(ImDrawList* d, const Rect& r, const std::vector<int>& rows, bool groups,
                int column) {
    const ImGuiIO& io = ImGui::GetIO();
    float& scroll = m_scroll[column];
    const std::string chosen = selectedId();
    const bool active = m_page != "store" || column == m_column;

    float total = 0.0f;
    float chosenAt = -1.0f;
    std::string group;
    for (const int i : rows) {
        const auto& row = m_view.rows[static_cast<size_t>(i)];
        if (groups && row.group != group) {
            group = row.group;
            total += group.empty() ? 8.0f : kGroup;
        }
        if (row.id == chosen && active) {
            chosenAt = total;
        }
        total += kRow;
    }
    if (m_follow && chosenAt >= 0.0f) {
        scroll = std::min(scroll, std::max(chosenAt - kGroup, 0.0f));
        scroll = std::max(scroll, chosenAt + kRow - r.h);
    }
    if (r.has(io.MousePos) && io.MouseWheel != 0.0f) {
        scroll -= io.MouseWheel * kRow * 2.0f;
        m_follow = false;
    }
    scroll = std::clamp(scroll, 0.0f, std::max(total - r.h, 0.0f));

    d->PushClipRect({r.x, r.y}, {r.x + r.w, r.y + r.h}, true);
    float y = r.y - scroll;
    group.clear();
    int place = 0;
    std::string clicked;
    int clickedPlace = -1;
    for (const int i : rows) {
        const auto& row = m_view.rows[static_cast<size_t>(i)];
        if (groups && row.group != group) {
            group = row.group;
            if (!group.empty()) {
                const std::string name = upper(group);
                const float w = width(m_ui.semibold(), 10.0f, name, 2.0f);
                put(d, m_ui.semibold(), 10.0f, {r.x + 14.0f, y + 12.0f},
                    ink(140, 190, 245, 0.75f), name, 2.0f);
                d->AddLine({r.x + 22.0f + w, y + 18.0f}, {r.x + r.w - 10.0f, y + 18.0f},
                           ink(170, 205, 255, 0.12f));
                y += kGroup;
            } else {
                y += 8.0f;
            }
        }
        const Rect line{r.x, y, r.w - 4.0f, kRow};
        const bool sel = active && row.id == chosen;
        const bool amber = row.mark == "amber";
        const bool over = line.has(io.MousePos) && r.has(io.MousePos);
        if (sel) {
            const ImU32 in = amber ? ink(255, 158, 56, 0.10f) : ink(89, 173, 255, 0.11f);
            const ImU32 out = amber ? ink(255, 158, 56, 0.005f) : ink(89, 173, 255, 0.005f);
            d->AddRectFilledMultiColor({line.x, y + 1.0f}, {line.x + line.w, y + kRow - 1.0f}, in,
                                       out, out, in);
            d->AddRectFilled({line.x, y + 1.0f}, {line.x + 2.0f, y + kRow - 1.0f},
                             amber ? ink(255, 158, 56, 1.0f) : ink(89, 173, 255, 1.0f));
        } else if (over) {
            d->AddRectFilled({line.x, y + 1.0f}, {line.x + line.w, y + kRow - 1.0f},
                             ink(170, 205, 255, 0.025f));
        }
        const float strength = row.dim ? 0.38f : sel ? 1.0f : 0.80f;
        if (row.mark == "blue" || amber) {
            d->AddCircleFilled({line.x + 14.0f, y + kRow * 0.5f}, 2.8f,
                               amber ? ink(255, 158, 56, row.dim ? 0.5f : 1.0f)
                                     : ink(89, 173, 255, row.dim ? 0.5f : 1.0f));
        }
        float valueW = 0.0f;
        if (row.value == "tick") {
            const float tx = line.x + line.w - 22.0f, ty = y + kRow * 0.5f;
            const ImU32 c = ink(190, 216, 250, strength);
            d->AddLine({tx, ty}, {tx + 4.0f, ty + 4.0f}, c, 1.6f);
            d->AddLine({tx + 4.0f, ty + 4.0f}, {tx + 12.0f, ty - 5.0f}, c, 1.6f);
            valueW = 12.0f;
        } else if (!row.value.empty()) {
            valueW = fitted(d, m_ui.semibold(), 12.0f, 10.0f,
                            {line.x + line.w - 10.0f, y + 8.0f}, line.w * 0.38f,
                            ink(190, 216, 250, strength * 0.75f), row.value, 0.6f, 1.0f);
        }
        fitted(d, sel ? m_ui.semibold() : m_ui.regular(), 14.5f, 12.0f, {line.x + 26.0f, y + 6.0f},
               line.w - 26.0f - valueW - 22.0f, ink(236, 244, 255, strength), row.label);
        if (over && ImGui::IsMouseClicked(0)) {
            clicked = row.id;
            clickedPlace = place;
        }
        y += kRow;
        ++place;
    }
    d->PopClipRect();
    // there is more above or below
    const float cx = r.x + r.w * 0.5f;
    const ImU32 more = ink(190, 220, 255, 0.55f);
    if (scroll > 0.5f) {
        d->AddTriangleFilled({cx - 6.0f, r.y - 3.0f}, {cx + 6.0f, r.y - 3.0f}, {cx, r.y - 9.0f},
                             more);
    }
    if (scroll < total - r.h - 0.5f) {
        d->AddTriangleFilled({cx - 6.0f, r.y + r.h + 3.0f}, {cx, r.y + r.h + 9.0f},
                             {cx + 6.0f, r.y + r.h + 3.0f}, more);
    }
    if (clickedPlace >= 0) {
        if (m_page == "store") {
            const bool again = m_column == column && m_index == clickedPlace;
            m_column = column;
            m_index = clickedPlace;
            if (io.KeyShift) {
                act("use_all", clicked);
            } else if (again) {
                act("use", clicked);
            }
        } else {
            m_selected[m_page] = clicked;
        }
    }
}

void Book::detailPanel(ImDrawList* d, const Rect& r) {
    glass(d, r);
    const ImGuiIO& io = ImGui::GetIO();
    const std::string id = selectedId();
    const auto* info = detail(id);
    if (info == nullptr) {
        return;
    }
    bool amber = false;
    for (const auto& row : m_view.rows) {
        amber = amber || (row.id == id && row.mark == "amber");
    }
    constexpr float kPad = 24.0f;
    const float x = r.x + kPad;
    const float w = r.w - 2.0f * kPad;
    float y = r.y + 20.0f;
    fitted(d, m_ui.light(), 28.0f, 18.0f, {x, y}, w, ink(242, 248, 255, 1.0f), info->title, 1.0f);
    y += 36.0f;
    if (!info->maker.empty()) {
        fitted(d, m_ui.regular(), 12.0f, 10.5f, {x, y}, w, ink(170, 200, 238, 0.55f), info->maker,
               0.6f);
        y += 19.0f;
    }
    y += 6.0f;
    d->AddRectFilled({x, y}, {x + 36.0f, y + 2.0f},
                     amber ? ink(255, 158, 56, 1.0f) : ink(89, 173, 255, 1.0f));
    d->AddRectFilled({x + 36.0f, y + 0.5f}, {x + w, y + 1.5f}, ink(170, 205, 255, 0.10f));
    y += 16.0f;

    // From the bottom: the action, why not, the costs; the words take what is left.
    float bottom = r.y + r.h - 20.0f;
    const bool hasAction = !info->action.empty();
    if (hasAction) {
        const bool can = info->blocked.empty();
        const Rect button{x, bottom - 38.0f, w, 38.0f};
        const bool over = can && button.has(io.MousePos);
        d->AddRectFilled({button.x, button.y}, {button.x + button.w, button.y + button.h},
                         ink(89, 173, 255, can ? (over ? 0.16f : 0.07f) : 0.012f), 2.0f);
        d->AddRect({button.x, button.y}, {button.x + button.w, button.y + button.h},
                   can ? ink(140, 200, 255, 0.85f) : ink(170, 205, 255, 0.20f), 2.0f);
        const float tw = std::min(width(m_ui.semibold(), 15.0f, info->action, 1.0f), w - 90.0f);
        const float left = button.x + (w - tw - 58.0f) * 0.5f;
        m_ui.keyCap(d, {left, button.y + 10.0f}, 10.5f, "ENTER", (can ? 0.9f : 0.35f) * m_alpha);
        fitted(d, m_ui.semibold(), 15.0f, 11.0f, {left + 58.0f, button.y + 11.0f}, w - 90.0f,
               ink(240, 248, 255, can ? 1.0f : 0.34f), info->action, 1.0f);
        bottom = button.y - 10.0f;
        if (over && ImGui::IsMouseClicked(0)) {
            act("use", id);
            return;
        }
    }
    if (!info->blocked.empty()) {
        const auto rows = wrap(m_ui.regular(), 13.0f, info->blocked, w);
        const float tall = std::min(static_cast<float>(rows.size()), 2.0f) * 13.0f * 1.45f;
        paragraph(d, m_ui.regular(), 13.0f, 11.0f, {x, bottom - tall, w, tall + 1.0f},
                  ink(255, 150, 130, 0.90f), info->blocked, hasAction);
        bottom -= tall + 8.0f;
    }
    if (!info->costs.empty()) {
        const float tall = 22.0f * static_cast<float>(info->costs.size());
        float cy = bottom - tall;
        d->AddLine({x, cy - 8.0f}, {x + w, cy - 8.0f}, ink(170, 205, 255, 0.10f));
        for (const auto& c : info->costs) {
            const bool enough = c.have >= c.of;
            const ImU32 main = enough ? ink(236, 244, 255, 0.92f) : ink(255, 150, 130, 0.95f);
            fitted(d, m_ui.semibold(), 10.5f, 9.0f, {x, cy + 4.0f}, w * 0.3f,
                   ink(190, 214, 245, 0.65f), upper(c.name), 1.6f);
            const float barX = x + w * 0.34f;
            const float barW = w * 0.44f;
            const float part =
                c.of > 0 ? std::clamp(static_cast<float>(c.have) / static_cast<float>(c.of), 0.0f,
                                      1.0f)
                         : 1.0f;
            d->AddRectFilled({barX, cy + 9.0f}, {barX + barW, cy + 11.0f},
                             ink(170, 205, 255, 0.13f));
            d->AddRectFilled({barX, cy + 9.0f}, {barX + barW * part, cy + 11.0f},
                             enough ? ink(89, 173, 255, 0.95f) : ink(255, 150, 130, 0.75f));
            const std::string count = std::to_string(c.have) + " / " + std::to_string(c.of);
            fitted(d, m_ui.semibold(), 13.0f, 10.0f, {x + w, cy + 2.0f}, w * 0.2f, main, count,
                   0.0f, 1.0f);
            cy += 22.0f;
        }
        bottom -= tall + 18.0f;
    }
    if (info->steps.empty()) {
        paragraph(d, m_ui.regular(), 15.0f, 12.5f, {x, y, w, bottom - y},
                  ink(214, 229, 250, 0.86f), info->text);
        return;
    }
    // words first, the steps right under them
    constexpr float kStep = 25.0f;
    const float want = kStep * static_cast<float>(info->steps.size()) + 26.0f;
    const float words = std::max(bottom - y - want, 42.0f);
    y += paragraph(d, m_ui.regular(), 15.0f, 12.5f, {x, y, w, words}, ink(214, 229, 250, 0.86f),
                   info->text);
    y += 12.0f;
    d->AddLine({x, y}, {x + w, y}, ink(170, 205, 255, 0.10f));
    y += 14.0f;
    for (const std::string& step : info->steps) {
        if (y + kStep > bottom + 1.0f) {
            break;
        }
        const bool done = step.rfind("[x] ", 0) == 0;
        const bool open = step.rfind("[ ] ", 0) == 0;
        const ImVec2 box{x + 1.0f, y + 3.0f};
        if (done || open) {
            d->AddRect(box, {box.x + 11.0f, box.y + 11.0f},
                       done ? ink(89, 173, 255, 0.75f) : ink(214, 232, 255, 0.80f), 1.5f, 0, 1.2f);
        }
        if (done) {
            d->AddLine({box.x + 2.5f, box.y + 5.5f}, {box.x + 4.6f, box.y + 8.0f},
                       ink(140, 208, 255, 1.0f), 1.6f);
            d->AddLine({box.x + 4.6f, box.y + 8.0f}, {box.x + 9.0f, box.y + 2.8f},
                       ink(140, 208, 255, 1.0f), 1.6f);
        }
        const bool tagged = done || open;
        fitted(d, m_ui.regular(), 14.5f, 11.0f, {x + 22.0f, y}, w - 22.0f,
               ink(236, 244, 255, done ? 0.45f : tagged ? 0.95f : 0.40f),
               tagged ? step.substr(4) : step);
        y += kStep;
    }
}

void Book::thingsPage(ImDrawList* d, const Rect& r) {
    if (m_view.rows.empty()) {
        const Rect box{r.x + (r.w - std::min(r.w, 620.0f)) * 0.5f, r.y, std::min(r.w, 620.0f),
                       r.h};
        glass(d, box);
        d->AddCircle({box.x + box.w * 0.5f, box.y + box.h * 0.40f}, 22.0f,
                     ink(170, 205, 255, 0.25f), 6, 1.2f);
        paragraph(d, m_ui.regular(), 16.0f, 12.0f,
                  {box.x + 40.0f, box.y + box.h * 0.40f + 44.0f, box.w - 80.0f, box.h * 0.4f},
                  ink(214, 229, 250, 0.70f), m_view.empty, true);
        return;
    }
    const float listW = std::clamp(r.w * 0.38f, 320.0f, 440.0f);
    const Rect left{r.x, r.y, listW, r.h};
    glass(d, left);
    std::vector<int> rows(m_view.rows.size());
    for (size_t i = 0; i < rows.size(); ++i) {
        rows[i] = static_cast<int>(i);
    }
    list(d, {left.x + 8.0f, left.y + 10.0f, left.w - 16.0f, left.h - 20.0f}, rows, true, 0);
    if (m_open && m_page != "map") {
        detailPanel(d, {r.x + listW + 16.0f, r.y, r.w - listW - 16.0f, r.h});
    }
}

void Book::storePage(ImDrawList* d, const Rect& r) {
    const float colW = (r.w - 16.0f) * 0.5f;
    const float tall = r.h - 134.0f;
    for (int c = 0; c < 2 && m_open && m_page == "store"; ++c) {
        const Rect box{r.x + static_cast<float>(c) * (colW + 16.0f), r.y, colW, tall};
        glass(d, box, c == m_column ? 1.6f : 0.7f);
        const char* name = c == 0 ? "CARRIED" : "IN THE STORE";
        put(d, m_ui.semibold(), 12.0f, {box.x + 22.0f, box.y + 15.0f},
            ink(232, 242, 255, c == m_column ? 1.0f : 0.55f), name, 3.0f);
        const auto rows = storeColumn(c);
        const std::string count = std::to_string(rows.size());
        fitted(d, m_ui.regular(), 12.0f, 10.0f, {box.x + box.w - 20.0f, box.y + 15.0f}, 60.0f,
               ink(190, 214, 245, 0.45f), count, 0.0f, 1.0f);
        d->AddLine({box.x + 16.0f, box.y + 39.0f}, {box.x + box.w - 16.0f, box.y + 39.0f},
                   ink(170, 205, 255, 0.14f));
        if (rows.empty()) {
            paragraph(d, m_ui.regular(), 14.0f, 11.0f,
                      {box.x + 30.0f, box.y + box.h * 0.42f, box.w - 60.0f, box.h * 0.3f},
                      ink(214, 229, 250, 0.45f), m_view.empty, true);
        } else {
            list(d, {box.x + 8.0f, box.y + 48.0f, box.w - 16.0f, box.h - 60.0f}, rows, false, c);
        }
    }
    if (!m_open || m_page != "store") {
        return;
    }
    const Rect strip{r.x, r.y + tall + 14.0f, r.w, 120.0f};
    glass(d, strip);
    if (const auto* info = detail(selectedId())) {
        fitted(d, m_ui.light(), 22.0f, 15.0f, {strip.x + 22.0f, strip.y + 14.0f}, strip.w * 0.6f,
               ink(242, 248, 255, 1.0f), info->title, 0.8f);
        fitted(d, m_ui.regular(), 12.0f, 10.0f, {strip.x + strip.w - 22.0f, strip.y + 22.0f},
               strip.w * 0.34f, ink(170, 200, 238, 0.55f), info->maker, 0.6f, 1.0f);
        const std::string& words = info->blocked.empty() ? info->text : info->blocked;
        paragraph(d, m_ui.regular(), 14.0f, 12.0f,
                  {strip.x + 22.0f, strip.y + 48.0f, strip.w - 44.0f, 62.0f},
                  info->blocked.empty() ? ink(214, 229, 250, 0.80f) : ink(255, 150, 130, 0.90f),
                  words);
    }
}

void Book::figure(ImDrawList* d, const Rect& r) {
    const ImGuiIO& io = ImGui::GetIO();
    // What is fitted where, and whose.
    int lit[6] = {}; // 0 nothing, 1 blue, 2 amber
    int count[6] = {};
    int chosen = -1;
    const std::string id = selectedId();
    for (const auto& row : m_view.rows) {
        const int p = placeOf(row.group);
        if (p < 0) {
            continue;
        }
        if (fittedRow(row)) {
            ++count[p];
            lit[p] = std::max(lit[p], row.mark == "amber" ? 2 : 1);
        }
        if (row.id == id) {
            chosen = p;
        }
    }
    // Drawn in a 200 x 430 space, centred.
    const float s = std::min(r.h / 450.0f, r.w / 400.0f);
    const ImVec2 o{r.x + r.w * 0.5f, r.y + (r.h - 430.0f * s) * 0.5f};
    const auto at = [&](float x, float y) { return ImVec2{o.x + x * s, o.y + y * s}; };
    const auto colour = [&](int p, float a) {
        return lit[p] == 2 ? ink(255, 158, 56, a)
                           : lit[p] == 1 ? ink(89, 173, 255, a) : ink(178, 208, 245, a * 0.45f);
    };
    int part = -1; // -1: the frame that is always there
    const auto stroke = [&](std::initializer_list<ImVec2> points, bool closed) {
        std::vector<ImVec2> p;
        for (const ImVec2& q : points) {
            p.push_back(at(q.x, q.y));
        }
        const ImDrawFlags flags = closed ? ImDrawFlags_Closed : ImDrawFlags_None;
        const int n = static_cast<int>(p.size());
        if (part >= 0 && (lit[part] != 0 || part == chosen)) {
            const float glow = part == chosen ? 0.22f + 0.05f * std::sin(m_time * 4.0f) : 0.13f;
            d->AddPolyline(p.data(), n, colour(part, glow), flags, 6.0f);
        }
        const ImU32 c = part < 0 ? ink(178, 208, 245, 0.34f)
                        : part == chosen && lit[part] == 0 ? ink(230, 242, 255, 0.90f)
                                                           : colour(part, 0.95f);
        d->AddPolyline(p.data(), n, c, flags, part >= 0 && lit[part] != 0 ? 1.6f : 1.1f);
    };
    const auto ring = [&](float x, float y, float radius) {
        const ImU32 c = part < 0 ? ink(178, 208, 245, 0.34f) : colour(part, 0.95f);
        if (part >= 0 && (lit[part] != 0 || part == chosen)) {
            d->AddCircle(at(x, y), radius * s, colour(part, 0.14f), 24, 6.0f);
        }
        d->AddCircle(at(x, y), radius * s, c, 24, 1.2f);
    };
    // the floor it is projected over
    for (int i = 0; i < 3; ++i) {
        d->AddEllipse(at(0, 418), {(62.0f + 20.0f * static_cast<float>(i)) * s,
                                   (8.0f + 3.0f * static_cast<float>(i)) * s},
                      ink(140, 195, 255, 0.16f - 0.04f * static_cast<float>(i)), 0.0f, 48, 1.0f);
    }
    // frame: head, neck, spine, hips
    stroke({{-27, 8}, {-12, 0}, {12, 0}, {27, 8}, {31, 40}, {22, 62}, {-22, 62}, {-31, 40}}, true);
    stroke({{-9, 62}, {-9, 76}}, false);
    stroke({{9, 62}, {9, 76}}, false);
    stroke({{-34, 188}, {34, 188}, {42, 214}, {14, 228}, {-14, 228}, {-42, 214}}, true);
    stroke({{-20, 168}, {-20, 188}}, false);
    stroke({{20, 168}, {20, 188}}, false);
    stroke({{0, 148}, {0, 188}}, false);
    part = 0; // eyes
    stroke({{-23, 22}, {23, 22}, {21, 37}, {-21, 37}}, true);
    ring(-11, 29.5f, 4.5f);
    ring(11, 29.5f, 4.5f);
    part = 3; // voice
    stroke({{-13, 47}, {13, 47}}, false);
    stroke({{-10, 52}, {10, 52}}, false);
    stroke({{-7, 57}, {7, 57}}, false);
    part = 2; // skin: the plates over the frame
    stroke({{-46, 80}, {-16, 74}, {16, 74}, {46, 80}, {38, 128}, {30, 168}, {-30, 168},
            {-38, 128}},
           true);
    stroke({{-46, 80}, {-58, 96}, {-44, 104}}, false);
    stroke({{46, 80}, {58, 96}, {44, 104}}, false);
    part = 4; // heart
    ring(0, 118, 17);
    ring(0, 118, 8);
    stroke({{0, 101}, {0, 90}}, false);
    stroke({{-15, 127}, {-24, 140}}, false);
    stroke({{15, 127}, {24, 140}}, false);
    part = 1; // arms
    for (const float m : {-1.0f, 1.0f}) {
        ring(m * 58.0f, 102, 9);
        stroke({{m * 62, 111}, {m * 73, 158}, {m * 64, 161}, {m * 53, 113}}, true);
        ring(m * 70.0f, 168, 7);
        stroke({{m * 67, 175}, {m * 78, 222}, {m * 70, 225}, {m * 63, 176}}, true);
        stroke({{m * 68, 228}, {m * 81, 226}, {m * 85, 243}, {m * 78, 252}}, false);
        stroke({{m * 70, 229}, {m * 68, 246}, {m * 72, 253}}, false);
    }
    part = 5; // legs
    for (const float m : {-1.0f, 1.0f}) {
        ring(m * 24.0f, 232, 8);
        stroke({{m * 15, 238}, {m * 36, 238}, {m * 34, 308}, {m * 21, 308}}, true);
        ring(m * 28.0f, 318, 9);
        stroke({{m * 20, 327}, {m * 37, 327}, {m * 33, 394}, {m * 24, 394}}, true);
        stroke({{m * 20, 396}, {m * 37, 396}, {m * 50, 416}, {m * 16, 416}}, true);
    }

    // the callouts: EYES ARM SKIN on the left, VOICE HEART LEGS on the right
    const ImVec2 anchor[6] = {{-23, 29}, {-66, 140}, {-37, 160}, {13, 52}, {17, 122}, {36, 290}};
    const float labelY[6] = {26, 130, 232, 56, 136, 268};
    for (int i = 0; i < 6; ++i) {
        const bool left = i < 3;
        const float edge = left ? r.x + 16.0f : r.x + r.w - 16.0f;
        const float y = o.y + labelY[i] * s;
        const float nameW = width(m_ui.semibold(), 11.0f, kPlaces[i], 2.4f);
        const ImVec2 to = at(anchor[i].x, anchor[i].y);
        const float end = left ? edge + 66.0f : edge - 66.0f;
        const ImU32 line = i == chosen ? ink(230, 242, 255, 0.80f)
                           : lit[i] != 0 ? colour(i, 0.60f)
                                         : ink(178, 208, 245, 0.22f);
        const ImVec2 elbow{left ? std::min(end + 16.0f, to.x) : std::max(end - 16.0f, to.x), y};
        d->AddLine({end, y}, elbow, line);
        d->AddLine(elbow, to, line);
        d->AddCircleFilled(to, 2.2f, line);
        const float x = left ? edge : edge - nameW;
        put(d, m_ui.semibold(), 11.0f, {x, y - 12.0f},
            lit[i] != 0 ? colour(i, 1.0f) : ink(214, 230, 250, i == chosen ? 0.95f : 0.55f),
            kPlaces[i], 2.4f);
        const std::string state = count[i] > 0 ? std::to_string(count[i]) + " fitted" : "empty";
        fitted(d, m_ui.regular(), 11.0f, 9.0f, {left ? edge : edge, y + 3.0f}, 80.0f,
               ink(178, 208, 245, 0.45f), state, 0.0f, left ? 0.0f : 1.0f);
        const Rect hit{left ? edge - 6.0f : edge - 80.0f, y - 18.0f, 86.0f, 38.0f};
        if (hit.has(io.MousePos) && ImGui::IsMouseClicked(0)) {
            for (const auto& row : m_view.rows) {
                if (placeOf(row.group) == i) {
                    m_selected[m_page] = row.id;
                    m_follow = true;
                    break;
                }
            }
        }
    }
}

void Book::bodyPage(ImDrawList* d, const Rect& r) {
    const float figureW = std::clamp(r.w * 0.34f, 340.0f, 420.0f);
    const float listW = std::clamp(r.w * 0.26f, 270.0f, 340.0f);
    const Rect left{r.x, r.y, figureW, r.h};
    glass(d, left);
    figure(d, left);
    const bool none = m_view.rows.empty(); // then one panel says so
    const Rect middle{r.x + figureW + 14.0f, r.y, none ? r.w - figureW - 14.0f : listW, r.h};
    glass(d, middle);
    if (none) {
        paragraph(d, m_ui.regular(), 14.0f, 11.0f,
                  {middle.x + 26.0f, middle.y + middle.h * 0.42f, middle.w - 52.0f,
                   middle.h * 0.4f},
                  ink(214, 229, 250, 0.60f), m_view.empty, true);
    } else {
        std::vector<int> rows(m_view.rows.size());
        for (size_t i = 0; i < rows.size(); ++i) {
            rows[i] = static_cast<int>(i);
        }
        list(d, {middle.x + 6.0f, middle.y + 10.0f, middle.w - 12.0f, middle.h - 20.0f}, rows,
             true, 0);
    }
    if (m_open && m_page == "body" && !none) {
        const float x = middle.x + middle.w + 14.0f;
        detailPanel(d, {x, r.y, r.x + r.w - x, r.h});
    }
}

void Book::draw(ImDrawList* d, ImVec2 display, float dt) {
    if (!m_open) {
        return;
    }
    m_dt = dt;
    m_time += dt;
    m_openT = std::min(m_openT + dt / 0.16f, 1.0f);
    m_pageT = std::min(m_pageT + dt / 0.14f, 1.0f);
    const auto ease = [](float t) { return 1.0f - (1.0f - t) * (1.0f - t); };

    // the world, darkened; a little of the drone's light from above
    m_alpha = ease(m_openT);
    d->AddRectFilled({0, 0}, display, ink(0, 1, 2, 0.93f));
    const float mid = display.x * 0.5f;
    d->AddRectFilledMultiColor({0, 0}, {mid, display.y * 0.5f}, ink(60, 130, 230, 0.0f),
                               ink(60, 130, 230, 0.014f), ink(60, 130, 230, 0.0f),
                               ink(60, 130, 230, 0.0f));
    d->AddRectFilledMultiColor({mid, 0}, {display.x, display.y * 0.5f}, ink(60, 130, 230, 0.014f),
                               ink(60, 130, 230, 0.0f), ink(60, 130, 230, 0.0f),
                               ink(60, 130, 230, 0.0f));
    for (float y = std::fmod(m_time * 3.0f, 4.0f); y < display.y; y += 4.0f) { // its raster
        d->AddRectFilled({0, y}, {display.x, y + 1.0f}, ink(150, 200, 255, 0.0022f));
    }

    const float cw = std::min(display.x - 96.0f, 1184.0f);
    const Rect top{(display.x - cw) * 0.5f, 22.0f, cw, 30.0f};
    header(d, top);
    if (!m_open) {
        return;
    }
    m_alpha = ease(m_openT) * ease(m_pageT);
    const float slide = (1.0f - ease(m_pageT)) * 9.0f;
    const bool map = m_page == "map";
    float bodyTop = 66.0f;
    if (!map) {
        fitted(d, m_ui.light(), 24.0f, 16.0f, {top.x, 64.0f + slide}, cw,
               ink(236, 244, 255, 0.95f), m_view.title, 4.0f);
        bodyTop = 102.0f;
    }
    const Rect body{top.x, bodyTop + slide, cw, display.y - bodyTop - (map ? 58.0f : 64.0f)};
    std::vector<Key> keys;
    const std::string page = m_page;
    if (map) {
        mapPage(d, body);
        keys.push_back({"DRAG|WASD", "LS", "move"});
        keys.push_back({"WHEEL", "LT RT", "zoom"});
        keys.push_back({"P|RMB", "X", "pin"});
        keys.push_back({"SPACE", "Y", "find me"});
        if (m_view.sheets.size() > 1) {
            keys.push_back({"LEFT|RIGHT", "D-PAD", "sheet"});
        }
        keys.push_back({"Q|E", "LB RB", "page"});
        keys.push_back({"M|ESC", "B", "close"});
    } else {
        if (page == "store") {
            storePage(d, body);
            keys.push_back({"UP|DOWN|LEFT|RIGHT", "D-PAD", "choose"});
            keys.push_back({"ENTER", "A", "move one"});
            keys.push_back({"SHIFT|ENTER", "X", "move all"});
        } else {
            if (page == "body") {
                bodyPage(d, body);
            } else {
                thingsPage(d, body);
            }
            keys.push_back({"UP|DOWN", "D-PAD", "choose"});
            keys.push_back({"ENTER", "A", page == "journal" ? "follow" : "use"});
        }
        keys.push_back({"Q|E", "LB RB", "page"});
        keys.push_back({"ESC", "B", "close"});
    }
    if (!m_open) {
        return;
    }
    m_alpha = ease(m_openT);
    footer(d, {top.x, display.y - 38.0f, cw, 20.0f}, keys);
}

} // namespace sandbox
