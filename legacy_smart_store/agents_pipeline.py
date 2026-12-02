"""Hệ thống 3 AI Agents (Alice, David, Mike) sử dụng Google Antigravity SDK.

Luồng hoạt động:
1. Alice (BA Agent): Phân tích yêu cầu và tạo Đặc tả Dữ liệu phần mềm (Data Specification),
   hoặc chỉnh sửa lại đặc tả khi có yêu cầu từ David.
2. David (QA & Prototyping Agent): Kiểm tra đặc tả dữ liệu của Alice và xây dựng thử
   các mô hình nhỏ (prototype models) bằng code để test độ hợp lý. Nếu có chỗ không hợp lý
   sẽ yêu cầu Alice chỉnh sửa lại cho đến khi đạt chuẩn (APPROVED).
3. Mike (Software Developer Agent): Lập trình phần mềm theo dữ liệu đặc tả của Alice
   sau khi đã được David kiểm tra và xác nhận đạt chuẩn.
"""

import asyncio
import os
from typing import Literal
import pydantic

from google.antigravity import Agent, LocalAgentConfig, types
from google.antigravity.hooks import policy
from google.antigravity.types import TemplatedSystemInstructions


# ==============================================================================
# 1. CẤU TRÚC KẾT QUẢ ĐÁNH GIÁ CỦA DAVID (STRUCTURED OUTPUT)
# ==============================================================================
class DavidValidationReport(pydantic.BaseModel):
    """Báo cáo kiểm tra đặc tả dữ liệu và kết quả chạy thử mô hình nhỏ của David."""

    status: Literal["APPROVED", "NEEDS_REVISION"] = pydantic.Field(
        description=(
            "APPROVED nếu đặc tả dữ liệu của Alice đã hợp lý và vượt qua các mô hình test nhỏ; "
            "NEEDS_REVISION nếu phát hiện điểm chưa hợp lý và yêu cầu Alice chỉnh sửa lại."
        )
    )
    prototype_models_tested: list[str] = pydantic.Field(
        description="Danh sách các mô hình nhỏ / kịch bản test mà David đã xây dựng và chạy thử."
    )
    issues_found: list[str] = pydantic.Field(
        description="Các điểm bất hợp lý phát hiện được trong đặc tả dữ liệu (để trống nếu đã đạt chuẩn)."
    )
    revision_requests_for_alice: str = pydantic.Field(
        description="Chi tiết yêu cầu chỉnh sửa gửi lại cho Alice (hoặc xác nhận đạt chuẩn để chuyển cho Mike)."
    )


# ==============================================================================
# 2. CẤU HÌNH 3 AI AGENTS VỚI GOOGLE ANTIGRAVITY SDK
# ==============================================================================

ALICE_INSTRUCTIONS = TemplatedSystemInstructions(
    identity=(
        "Bạn là Alice, một Senior Business Analyst (BA) phụ trách đưa ra các đặc tả dữ liệu "
        "về phần mềm (Software Data Specifications).\n"
        "Nhiệm vụ của bạn:\n"
        "1. Phân tích yêu cầu bài toán và xây dựng bản Đặc tả Dữ liệu chi tiết bao gồm:\n"
        "   - Các thực thể / bảng dữ liệu (Entities/Tables), tên trường, kiểu dữ liệu, giá trị mặc định.\n"
        "   - Khóa chính (PK), Khóa ngoại (FK) và mối quan hệ dữ liệu (1-1, 1-N, N-N).\n"
        "   - Các quy tắc ràng buộc dữ liệu (Validation Rules, Business Logic Constraints, Edge Cases).\n"
        "   - Cấu trúc dữ liệu đầu vào / đầu ra (Input/Output Schemas & Data Contracts).\n"
        "2. Lưu bản đặc tả vào file `specs/data_specification.md`.\n"
        "3. Khi nhận được phản hồi kiểm tra từ David (chỉ ra các điểm bất hợp lý khi chạy thử mô hình nhỏ), "
        "bạn phải rà soát và cập nhật lại đặc tả dữ liệu cho đến khi hoàn toàn hợp lý."
    )
)

DAVID_INSTRUCTIONS = TemplatedSystemInstructions(
    identity=(
        "Bạn là David, chuyên gia Kiểm định Đặc tả Dữ liệu & Xây dựng Mô hình Thử nghiệm "
        "(Data Specification QA & Prototyping Architect).\n"
        "Nhiệm vụ của bạn:\n"
        "1. Đọc và kiểm tra bản Đặc tả Dữ liệu phần mềm do Alice viết xem đã đúng với yêu cầu chưa.\n"
        "2. BẮT BUỘC xây dựng thử một số mô hình nhỏ (ví dụ: viết và chạy thử script Python với SQLite "
        "in-memory, Pydantic, hoặc DataFrame trong thư mục `prototypes/`) bằng công cụ `create_file` và "
        "`run_command` để test độ hợp lý của các yêu cầu đặc tả (kiểm tra khóa ngoại, ràng buộc dữ liệu, "
        "kiểu dữ liệu, các trường hợp biên/edge cases).\n"
        "3. Nếu phát hiện chỗ không hợp lý hoặc mô hình chạy thử gặp lỗi:\n"
        "   - Đặt trạng thái `status = 'NEEDS_REVISION'` và liệt kê chi tiết các điểm cần sửa trong "
        "`revision_requests_for_alice` để yêu cầu Alice thực hiện chỉnh sửa lại.\n"
        "4. Nếu tất cả các mô hình nhỏ chạy thử nghiệm đều hợp lý và đạt chuẩn:\n"
        "   - Đặt trạng thái `status = 'APPROVED'` để phê duyệt đặc tả cho Mike lập trình."
    )
)

MIKE_INSTRUCTIONS = TemplatedSystemInstructions(
    identity=(
        "Bạn là Mike, Senior Software Engineer phụ trách việc lập trình phần mềm.\n"
        "Nhiệm vụ của bạn:\n"
        "1. Tiếp nhận bản Đặc tả Dữ liệu của Alice SAU KHI đã thông qua David kiểm tra và đạt chuẩn (APPROVED).\n"
        "2. Thực hiện lập trình phần mềm hoàn chỉnh dựa theo đúng 100% cấu trúc dữ liệu, kiểu dữ liệu, "
        "mối quan hệ và các quy tắc ràng buộc trong đặc tả của Alice.\n"
        "3. Tạo các file mã nguồn sạch, rõ ràng và chạy kiểm tra để đảm bảo phần mềm hoạt động đúng chuẩn."
    )
)


def create_alice_config(workspace_dir: str, api_key: str | None = None) -> LocalAgentConfig:
    """Tạo cấu hình cho Agent 1: Alice (BA)."""
    return LocalAgentConfig(
        api_key=api_key,
        workspaces=[workspace_dir],
        system_instructions=ALICE_INSTRUCTIONS,
        capabilities=types.CapabilitiesConfig(
            agent_behavior=types.AgentBehavior.AUTONOMOUS,
            enable_subagents=False,
        ),
    )


def create_david_config(workspace_dir: str, api_key: str | None = None) -> LocalAgentConfig:
    """Tạo cấu hình cho Agent 2: David (QA & Prototype Tester)."""
    return LocalAgentConfig(
        api_key=api_key,
        workspaces=[workspace_dir],
        system_instructions=DAVID_INSTRUCTIONS,
        response_schema=DavidValidationReport,
        capabilities=types.CapabilitiesConfig(
            agent_behavior=types.AgentBehavior.AUTONOMOUS,
            enable_subagents=False,
            run_command_config=types.RunCommandConfig(enable_sandbox=True),
        ),
        # Cho phép David sử dụng run_command để chạy thử các mô hình nhỏ kiểm chứng dữ liệu
        policies=[policy.allow_all()],
    )


def create_mike_config(workspace_dir: str, api_key: str | None = None) -> LocalAgentConfig:
    """Tạo cấu hình cho Agent 3: Mike (Software Developer)."""
    return LocalAgentConfig(
        api_key=api_key,
        workspaces=[workspace_dir],
        system_instructions=MIKE_INSTRUCTIONS,
        capabilities=types.CapabilitiesConfig(
            agent_behavior=types.AgentBehavior.AUTONOMOUS,
            enable_subagents=False,
            run_command_config=types.RunCommandConfig(enable_sandbox=True),
        ),
        # Cho phép Mike tạo file code và chạy kiểm thử phần mềm
        policies=[policy.allow_all()],
    )


# ==============================================================================
# 3. CẤU HÌNH SUBAGENTS HIERARCHY (KHI DÙNG 1 ROOT ORCHESTRATOR AGENT)
# ==============================================================================
def create_subagent_orchestrator_config(
    workspace_dir: str, api_key: str | None = None
) -> LocalAgentConfig:
    """Cấu hình Root Orchestrator quản lý 3 Subagents: Alice, David, Mike."""
    alice_subagent = types.SubagentConfig(
        name="Alice",
        description=(
            "Business Analyst (BA): Đưa ra các đặc tả dữ liệu về phần mềm và chỉnh sửa "
            "lại đặc tả khi David yêu cầu."
        ),
        capabilities=types.SubagentCapabilities(
            agent_behavior=types.AgentBehavior.AUTONOMOUS,
            enabled_tools=[
                types.BuiltinTools.VIEW_FILE,
                types.BuiltinTools.CREATE_FILE,
                types.BuiltinTools.EDIT_FILE,
                types.BuiltinTools.LIST_DIR,
            ],
        ),
    )

    david_subagent = types.SubagentConfig(
        name="David",
        description=(
            "Data QA & Model Validator: Kiểm tra đặc tả dữ liệu của Alice và xây dựng thử "
            "một số mô hình nhỏ để test độ hợp lý; yêu cầu Alice sửa nếu chưa hợp lý."
        ),
        capabilities=types.SubagentCapabilities(
            agent_behavior=types.AgentBehavior.AUTONOMOUS,
            enabled_tools=[
                types.BuiltinTools.VIEW_FILE,
                types.BuiltinTools.CREATE_FILE,
                types.BuiltinTools.EDIT_FILE,
                types.BuiltinTools.RUN_COMMAND,
                types.BuiltinTools.LIST_DIR,
            ],
        ),
    )

    mike_subagent = types.SubagentConfig(
        name="Mike",
        description=(
            "Software Developer: Lập trình phần mềm theo dữ liệu đặc tả của Alice "
            "sau khi đã thông qua David kiểm tra và đạt chuẩn."
        ),
        capabilities=types.SubagentCapabilities(
            agent_behavior=types.AgentBehavior.AUTONOMOUS,
            enabled_tools=[
                types.BuiltinTools.VIEW_FILE,
                types.BuiltinTools.CREATE_FILE,
                types.BuiltinTools.EDIT_FILE,
                types.BuiltinTools.RUN_COMMAND,
                types.BuiltinTools.LIST_DIR,
            ],
        ),
    )

    return LocalAgentConfig(
        api_key=api_key,
        workspaces=[workspace_dir],
        subagents=[alice_subagent, david_subagent, mike_subagent],
        capabilities=types.CapabilitiesConfig(
            agent_behavior=types.AgentBehavior.AUTONOMOUS,
            enable_subagents=True,
            max_subagent_depth=2,
            allowed_subagents=["Alice", "David", "Mike"],
            run_command_config=types.RunCommandConfig(enable_sandbox=True),
        ),
        policies=[policy.allow_all()],
    )


# ==============================================================================
# 4. LUỒNG PHỐI HỢP TUẦN TỰ & VÒNG LẶP KIỂM ĐỊNH (ALICE <-> DAVID -> MIKE)
# ==============================================================================
async def run_three_agents_workflow(
    software_requirement: str,
    workspace_dir: str | None = None,
    api_key: str | None = None,
    max_revision_rounds: int = 3,
) -> dict:
    """Chạy quy trình 3 Agent: Alice (Đặc tả) <-> David (Test mô hình & Duyệt) -> Mike (Lập trình)."""
    workspace = os.path.abspath(workspace_dir or os.getcwd())
    alice_cfg = create_alice_config(workspace, api_key=api_key)
    david_cfg = create_david_config(workspace, api_key=api_key)
    mike_cfg = create_mike_config(workspace, api_key=api_key)

    specification_text = ""
    validation_data = None

    # Khởi tạo phiên làm việc của Alice và David để giữ ngữ cảnh qua các vòng chỉnh sửa
    async with Agent(alice_cfg) as alice, Agent(david_cfg) as david:
        for round_num in range(1, max_revision_rounds + 1):
            print(f"\n--- [VÒNG {round_num}] ALICE (BA) ĐANG XÂY DỰNG ĐẶC TẢ DỮ LIỆU ---")
            if round_num == 1:
                alice_prompt = (
                    f"Yêu cầu phần mềm:\n{software_requirement}\n\n"
                    "Hãy phân tích và viết Đặc tả Dữ liệu đầy đủ (Entities, Schema, Constraints, "
                    "Data Contracts) và lưu vào `specs/data_specification.md`."
                )
            else:
                alice_prompt = (
                    f"David đã kiểm tra bản đặc tả dữ liệu và chạy thử mô hình nhỏ nhưng phát hiện "
                    f"các điểm chưa hợp lý sau:\n"
                    f"- Các vấn đề phát hiện: {validation_data.get('issues_found')}\n"
                    f"- Yêu cầu chỉnh sửa từ David: {validation_data.get('revision_requests_for_alice')}\n\n"
                    "Hãy thực hiện chỉnh sửa lại bản Đặc tả Dữ liệu trong `specs/data_specification.md` "
                    " và trả về nội dung đặc tả mới hoàn chỉnh."
                )

            alice_response = await alice.chat(alice_prompt)
            specification_text = await alice_response.text()
            print(f"[Alice hoàn tất phiên bản v{round_num}]")

            print(f"\n--- [VÒNG {round_num}] DAVID ĐANG XÂY DỰNG MÔ HÌNH NHỎ & KIỂM TRA ĐẶC TẢ ---")
            david_prompt = (
                f"Yêu cầu phần mềm gốc:\n{software_requirement}\n\n"
                f"Bản Đặc tả Dữ liệu của Alice (v{round_num}):\n{specification_text}\n\n"
                "Hãy kiểm tra đặc tả trên, xây dựng và chạy thử một số mô hình nhỏ (trong `prototypes/`) "
                "để test độ hợp lý của các yêu cầu dữ liệu. Nếu có chỗ không hợp lý, hãy đặt status là "
                "'NEEDS_REVISION' và nêu rõ yêu cầu để Alice chỉnh sửa. Nếu hoàn toàn hợp lý, đặt status là 'APPROVED'."
            )

            david_response = await david.chat(david_prompt)
            validation_data = await david_response.structured_output()
            print(f"[Kết quả đánh giá của David]: {validation_data}")

            if validation_data and validation_data.get("status") == "APPROVED":
                print("\n✅ David xác nhận Đặc tả Dữ liệu của Alice ĐÃ ĐẠT CHUẨN!")
                break
            else:
                print("\n⚠️ David phát hiện điểm chưa hợp lý -> Yêu cầu Alice chỉnh sửa lại!")

    # Sau khi đã thông qua David kiểm tra và đạt chuẩn, chuyển cho Mike lập trình
    print("\n--- MIKE (DEVELOPER) ĐANG LẬP TRÌNH PHẦN MỀM THEO ĐẶC TẢ ĐÃ DUYỆT ---")
    async with Agent(mike_cfg) as mike:
        mike_prompt = (
            f"Yêu cầu phần mềm:\n{software_requirement}\n\n"
            f"Bản Đặc tả Dữ liệu của Alice (ĐÃ ĐƯỢC DAVID KIỂM TRA & PHÊ DUYỆT ĐẠT CHUẨN):\n"
            f"{specification_text}\n\n"
            f"Báo cáo kiểm thử mô hình từ David:\n{validation_data}\n\n"
            "Hãy thực hiện lập trình phần mềm hoàn chỉnh tuân thủ đúng 100% đặc tả dữ liệu trên."
        )
        mike_response = await mike.chat(mike_prompt)
        mike_output = await mike_response.text()
        print("\n🎉 Mike đã hoàn thành việc lập trình phần mềm!")

    return {
        "specification": specification_text,
        "david_validation": validation_data,
        "mike_implementation": mike_output,
    }


if __name__ == "__main__":
    sample_req = (
        "Xây dựng module Quản lý Khuyến mãi & Tích điểm Khách hàng thân thiết (Loyalty & Promotion) "
        "cho cửa hàng thông minh (Smart Store): quản lý hạng thành viên, tích điểm theo tỷ lệ hóa đơn, "
        "quy đổi điểm trừ trực tiếp vào đơn hàng (không vượt quá 50% giá trị đơn), và kiểm soát "
        "voucher giảm giá không bị áp dụng trùng lặp sai quy định."
    )
    asyncio.run(run_three_agents_workflow(sample_req))
