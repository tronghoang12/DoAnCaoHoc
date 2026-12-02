"""
Module narrative_engine.py:
Natural Language Generation (NLG) Engine - Bộ sinh câu từ nhận xét kinh doanh linh hoạt.
Giúp báo cáo không bị rập khuôn, thay đổi cấu trúc câu tự nhiên dựa theo bối cảnh số liệu.
"""

import random
from typing import Dict, Any, List

class NarrativeEngine:
    """Bộ tạo văn phong và nhận định kinh doanh thông minh."""

    @staticmethod
    def narrate_growth(growth_rate: float, metric_name: str = "Doanh thu") -> str:
        """Sinh nhận xét về tăng trưởng với nhiều biến thể ngôn từ phong phú."""
        abs_rate = abs(growth_rate)
        
        if growth_rate >= 15.0:
            openings = [
                f"Ghi nhận bước nhảy vọt đầy ấn tượng của {metric_name.lower()} với mức tăng trưởng lên tới {abs_rate:.1f}%.",
                f"Chỉ số {metric_name.lower()} bứt phá mạnh mẽ, đạt đà tăng {abs_rate:.1f}% so với chu kỳ trước.",
                f"Điểm sáng nổi bật trong kỳ nằm ở sự tăng tốc rõ rệt của {metric_name.lower()}, mở rộng thêm {abs_rate:.1f}%."
            ]
            insights = [
                "Tín hiệu này phản ánh sức hút ngày càng lớn của các chiến dịch thúc đẩy bán hàng.",
                "Động lực tăng trưởng này cho thấy cơ sở đang khai thác rất tốt nhu cầu thị trường hiện tại.",
                "Đây là xung lực tích cực cần tiếp tục duy trì và nhân rộng trong các tháng tiếp theo."
            ]
        elif growth_rate >= 3.0:
            openings = [
                f"{metric_name} duy trì đà tăng trưởng ổn định ở mức +{abs_rate:.1f}%.",
                f"Hoạt động kinh doanh ghi nhận mức cải thiện nhẹ nhàng nhưng chắc chắn, tăng +{abs_rate:.1f}%.",
                f"Xu hướng chung cho thấy {metric_name.lower()} nhích lên {abs_rate:.1f}% so với cùng kỳ."
            ]
            insights = [
                "Cửa hàng đang vận hành ở trạng thái cân bằng tốt giữa doanh số và nguồn lực.",
                "Tốc độ phát triển này bảo đảm sự an toàn và kiểm soát tốt chất lượng dịch vụ.",
                "Dòng tiền duy trì tính nhịp nhàng, là nền tảng vững để thử nghiệm các gói dịch vụ mới."
            ]
        elif growth_rate >= -3.0:
            openings = [
                f"{metric_name} gần như đi ngang với biên độ dao động không đáng kể ({growth_rate:+.1f}%).",
                f"Số liệu {metric_name.lower()} ghi nhận sự ổn định tương đối, giữ nhịp tương đương kỳ trước.",
                f"Thị trường duy trì trạng thái bão hòa tạm thời, biến động {metric_name.lower()} xấp xỉ {growth_rate:+.1f}%."
            ]
            insights = [
                "Cần tạo thêm các điểm chạm kích cầu mới để phá vỡ giai đoạn tích lũy đi ngang này.",
                "Sự bình ổn này đòi hỏi quán cần sớm tung ra các gói combo mới để khơi thông dòng khách.",
                "Đây là thời điểm thích hợp để rà soát chất lượng dịch vụ thay vì chỉ tập trung mở rộng quy mô."
            ]
        elif growth_rate >= -15.0:
            openings = [
                f"{metric_name} có dấu hiệu chững lại và sụt giảm nhẹ khoảng {abs_rate:.1f}%.",
                f"Ghi nhận mức điều chỉnh giảm {abs_rate:.1f}% đối với chỉ số {metric_name.lower()}.",
                f"Áp lực suy giảm xuất hiện trong chu kỳ này khiến {metric_name.lower()} tụt {abs_rate:.1f}%."
            ]
            insights = [
                "Quản lý cần chú ý kiểm tra lại tỷ lệ khách quay lại và các phản hồi về giá.",
                "Nguyên nhân có thể đến từ yếu tố mùa vụ hoặc sự cạnh tranh gia tăng ở khu vực lân cận.",
                "Cần kích hoạt ngay các chương trình ưu đãi tri ân để kéo khách hàng thân thiết trở lại quán."
            ]
        else:
            openings = [
                f"BÁO ĐỘNG ĐỎ: {metric_name} sụt giảm nghiêm trọng tới -{abs_rate:.1f}%.",
                f"Chỉ số {metric_name.lower()} lao dốc mạnh -{abs_rate:.1f}%, phát đi cảnh báo rủi ro vận hành.",
                f"Khủng hoảng dòng tiền cục bộ khi {metric_name.lower()} bốc hơi {abs_rate:.1f}% so với kỳ trước."
            ]
            insights = [
                "Cần khẩn cấp triệu tập cuộc họp rà soát quy trình phục vụ, thái độ nhân viên và chính sách giá.",
                "Rủi ro rời bỏ của tệp khách hàng quen đang ở mức rất cao, cần hành động can thiệp tức thì.",
                "Khuyến nghị dừng ngay các chi phí chưa thiết yếu để bảo toàn dòng vốn lưu động."
            ]

        return f"{random.choice(openings)} {random.choice(insights)}"

    @staticmethod
    def narrate_rfm_customer_segments(rfm_summary: Dict[str, int], total_customers: int) -> str:
        """Sinh nhận xét đa dạng cho Báo cáo Phân khúc Khách hàng RFM."""
        vip_cnt = rfm_summary.get("VIP/Champions", 0)
        at_risk_cnt = rfm_summary.get("At-Risk/Churn", 0)
        loyal_cnt = rfm_summary.get("Loyal", 0)
        
        vip_pct = (vip_cnt / max(total_customers, 1)) * 100
        at_risk_pct = (at_risk_cnt / max(total_customers, 1)) * 100

        intros = [
            f"Bức tranh phân khúc khách hàng qua mô hình RFM phản ánh cơ cấu tương đối rõ nét:",
            f"Kết quả bóc tách dữ liệu theo chu kỳ tương tác (RFM) ghi nhận các điểm then chốt sau:",
            f"Đánh giá sức khỏe tệp khách hàng thông qua tần suất và giá trị chi tiêu cho thấy:"
        ]

        vip_assessments = [
            f"Nhóm khách hàng tinh hoa (VIP & Thân thiết) chiếm {vip_pct:.1f}% ({vip_cnt + loyal_cnt} khách), đóng vai trò 'xương sống' tạo nên sự ổn định tài chính.",
            f"Điểm tựa lớn nhất của cơ sở nằm ở nhóm {vip_pct:.1f}% khách hàng VIP có mức độ gắn kết cao và tần suất ghé quán vượt trội.",
            f"Tỷ lệ {vip_pct:.1f}% khách hàng cốt lõi trung thành là một tài sản giá trị, cần được bảo vệ bằng các chính sách chăm sóc đặc quyền."
        ]

        risk_assessments = [
            f"Tuy nhiên, hệ thống ghi nhận có đến {at_risk_pct:.1f}% ({at_risk_cnt} khách) thuộc nhóm có nguy cơ rời bỏ cao (At-Risk).",
            f"Ở chiều ngược lại, nguy cơ xói mòn khách hàng hiện hữu khi có {at_risk_pct:.1f}% khách đã lâu không quay lại trải nghiệm.",
            f"Mối đe dọa đáng kể nằm ở con số {at_risk_cnt} khách hàng đang nguội lạnh tương tác, cần biện pháp hâm nóng kịp thời."
        ]

        return f"{random.choice(intros)}\n• {random.choice(vip_assessments)}\n• {random.choice(risk_assessments)}"

    @staticmethod
    def narrate_bcg_matrix(stars: List[str], cows: List[str], dogs: List[str]) -> str:
        """Sinh nhận xét đa dạng cho Ma trận BCG phân loại dịch vụ."""
        star_str = ", ".join(stars[:2]) if stars else "chưa rõ nét"
        cow_str = ", ".join(cows[:2]) if cows else "chưa định hình"
        dog_str = ", ".join(dogs[:2]) if dogs else "không đáng kể"

        templates = [
            f"Phân tích danh mục qua Ma trận BCG cho thấy cơ sở sở hữu 'Ngôi sao' sáng giá là [{star_str}], "
            f"kết hợp cùng nguồn tạo dòng tiền ổn định từ nhóm 'Bò sữa' [{cow_str}]. "
            f"Trong khi đó, cần sớm rà soát cải tiến hoặc loại bỏ nhóm dịch vụ kém hiệu quả như [{dog_str}] để tinh gọn chi phí vận hành.",

            f"Cơ cấu định vị dịch vụ đang phân hóa tích cực: [{star_str}] giữ vai trò mũi nhọn tăng trưởng, "
            f"trong khi [{cow_str}] là nguồn thu đều đặn bảo đảm doanh số hàng ngày. "
            f"Ngược lại, các dịch vụ đuôi dài thuộc nhóm kém hấp dẫn [{dog_str}] cần được đóng gói lại thành combo hoặc cắt giảm thời lượng phục vụ.",

            f"Chiến lược danh mục hiện tại: Tập trung dồn ngân sách marketing và nhân sự cho các dịch vụ chủ lực [{star_str}], "
            f"tận dụng dòng tiền từ [{cow_str}] để tái đầu tư, đồng thời nhanh chóng loại bỏ gánh nặng chi phí của nhóm dịch vụ nhóm suy yếu [{dog_str}]."
        ]
        return random.choice(templates)