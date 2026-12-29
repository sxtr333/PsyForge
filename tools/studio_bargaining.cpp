// Offline chronological audit of the NBER Best Offer file. No row-level output.
// Input: the unquoted CSV through stdin. No price, text or target outcome is used.
#include <algorithm>
#include <array>
#include <charconv>
#include <cstdint>
#include <iostream>
#include <stdexcept>
#include <string>
#include <string_view>
#include <tuple>
#include <vector>
using namespace std;

constexpr uint64_t cut = 20130101000000ULL;
constexpr uint64_t day = 1000000; // YYYYMMDDhhmmss / day, never a duration
constexpr string_view header =
    "anon_item_id,anon_thread_id,anon_byr_id,anon_slr_id,src_cre_dt,fdbk_score_src,"
    "fdbk_pstv_src,offr_type_id,status_id,offr_price,src_cre_date,response_time,"
    "slr_hist,byr_hist,any_mssg,byr_us";

static void check(bool ok) {
    if (!ok) throw runtime_error("unexpected schema");
}

static uint32_t number(string_view s) {
    uint32_t n = 0;
    auto r = from_chars(s.data(), s.data()+s.size(), n);
    check(r.ec == errc{} && r.ptr == s.data()+s.size());
    return n;
}

static uint64_t stamp(string_view s) {
    constexpr string_view months = "janfebmaraprmayjunjulaugsepoctnovdec";
    constexpr unsigned length[] = {31,28,31,30,31,30,31,31,30,31,30,31};
    check(s.size()==18 && s[9]==' ' && s[12]==':' && s[15]==':');
    auto pos = months.find(s.substr(2,3));
    check(pos!=string_view::npos && pos%3==0);
    auto y=number(s.substr(5,4)), d=number(s.substr(0,2));
    auto h=number(s.substr(10,2)), m=number(s.substr(13,2)), sec=number(s.substr(16,2));
    bool leap = y%4==0 && (y%100!=0 || y%400==0);
    check(y>=1900 && y<=2100 && d>0 && d<=length[pos/3]+unsigned(leap && pos==3));
    check(h<24 && m<60 && sec<60);
    return (y*10000+100*(pos/3+1)+d)*day+h*10000+m*100+sec;
}

struct Row {
    uint64_t at;
    uint32_t buyer, thread;
    uint8_t type;
    bool follow;
};

static Row parse(string_view line) {
    array<string_view,16> col;
    for (size_t i=0; i<col.size(); ++i) {
        auto pos = line.find(',');
        check((pos==string_view::npos)==(i+1==col.size()));
        col[i]=line.substr(0,pos);
        if (pos!=string_view::npos) line.remove_prefix(pos+1);
    }
    auto at=stamp(col[10]);
    auto type=number(col[7]);
    check(type<=2);
    bool follow=at<cut && type==2 && number(col[8])==7;
    return {at,number(col[2]),number(col[1]),uint8_t(type),follow};
}

struct Totals {
    uint64_t buyers=0, ambiguous=0, few_days=0, repeated=0, eligible=0;
    uint64_t linked=0, unknown=0, late=0, equal=0, after=0, affected=0, affected6=0;
    uint64_t distinct=0, beyond_cut=0, before_next=0, at_next=0, after_next=0;

    void print() const {
        cout << "{\"buyers\":" << buyers << ",\"ambiguous\":" << ambiguous
             << ",\"few_days\":" << few_days << ",\"distinct\":" << distinct
             << ",\"repeated\":" << repeated << ",\"eligible\":" << eligible
             << ",\"linked\":" << linked << ",\"unknown\":" << unknown
             << ",\"late\":" << late << ",\"equal\":" << equal << ",\"after\":" << after
             << ",\"affected\":" << affected << ",\"affected6\":" << affected6
             << ",\"beyond_cut\":" << beyond_cut << ",\"before_next\":" << before_next
             << ",\"at_next\":" << at_next << ",\"after_next\":" << after_next << "}";
    }
};

struct Offer { uint64_t at, reply; bool follow; };

// Rows are sorted by buyer, thread and time. Ties never resolve by file order.
static void audit(vector<Offer>& offers, Totals& t) {
    if (offers.empty()) return;
    sort(offers.begin(),offers.end(),[](auto a,auto b){return a.at<b.at;});
    size_t n=0, days=0;
    while (n<offers.size() && offers[n].at<cut) {
        days+=n==0 || offers[n-1].at/day!=offers[n].at/day;
        ++n;
    }
    if (n==offers.size()) return;
    ++t.buyers;
    if (n+1<offers.size() && offers[n+1].at==offers[n].at) { ++t.ambiguous; return; }
    if (days<2) { ++t.few_days; return; }
    ++t.distinct;
    if (days<n) { ++t.repeated; return; }
    ++t.eligible;
    bool any=false, recent=false;
    for (size_t i=0; i<n; ++i) {
        auto offer=offers[i];
        if (!offer.follow) continue;
        if (!offer.reply) { ++t.unknown; continue; }
        ++t.linked;
        auto next=offers[i+1].at;
        if (offer.reply<next) ++t.before_next;
        if (offer.reply==next) ++t.at_next;
        if (offer.reply>next) ++t.after_next;
        t.beyond_cut+=offer.reply>=cut;
        auto limit=min(next,cut);
        if (offer.reply<limit) continue;
        ++t.late;
        if (offer.reply==limit) ++t.equal;
        else ++t.after;
        any=true;
        recent|=n-i<=6;
    }
    t.affected+=any;
    t.affected6+=recent;
}

int main() {
    ios::sync_with_stdio(false);
    cin.tie(nullptr);
    uint64_t lines=0;
    try {
        vector<Row> rows;
        rows.reserve(60000000);
        string line;
        while (getline(cin,line)) {
            if (!line.empty() && line.back()=='\r') line.pop_back();
            if (++lines==1) { check(line==header); continue; }
            auto r=parse(line);
            // Keep all moves in order to check adjacency, even across the cutoff.
            rows.push_back(r);
        }
        check(cin.eof() && !rows.empty());
        sort(rows.begin(),rows.end(),[](const Row& a,const Row& b) {
            return tie(a.buyer,a.thread,a.at)<tie(b.buyer,b.thread,b.at);
        });
        Totals all, sample;
        vector<Offer> offers;
        uint64_t incoming=0, accounts=0;
        for (size_t start=0; start<rows.size();) {
            offers.clear();
            ++accounts;
            size_t end=start;
            while (end<rows.size() && rows[end].buyer==rows[start].buyer) ++end;
            for (size_t i=start; i<end; ++i) {
                const auto& r=rows[i];
                if (r.type!=2) continue;
                ++incoming;
                auto shares=[&](size_t j){return j<end && rows[j].thread==r.thread;};
                bool tie_prev=i>start && shares(i-1) && rows[i-1].at==r.at;
                uint64_t reply=0;
                if (r.follow && !tie_prev && shares(i+1) && rows[i+1].type==1
                    && rows[i+1].at>r.at && !(shares(i+2) && rows[i+2].at==rows[i+1].at))
                    reply=rows[i+1].at;
                offers.push_back({r.at,reply,r.follow});
            }
            audit(offers,all);
            if (rows[start].buyer%100==0) audit(offers,sample);
            start=end;
        }
        cout << "{\"rows\":" << rows.size() << ",\"accounts\":" << accounts
             << ",\"incoming\":" << incoming << ",\"all\":";
        all.print();
        cout << ",\"sample\":";
        sample.print();
        cout << "}\n";
    } catch (const exception&) {
        cerr << "Invalid input or resource error near line " << lines << "\n";
        return 1;
    }
}
