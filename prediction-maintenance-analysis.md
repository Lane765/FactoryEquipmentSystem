# FactoryEquipmentSystem1 - 预测性维护模块问题分析报告

---

## 一、🔴 严重问题（直接影响功能运行）

### 1. `_simulate_prediction` 方法被定义了两次（Python 覆盖 Bug）

**文件**: `utils/ml_utils.py`
**位置**: 第292行 和 第416行

**问题**: `_simulate_prediction` 方法在同一个类中定义了两次：
- 第一个版本（292-358行）：中文注释，返回 `fault_score` 作为概率值（0-100整数）
- 第二个版本（416-484行）：英文注释，返回 `fault_probability`（0-1浮点数），并调用了 `_harmonize_prediction`

**Python 行为**: 第二个定义**完全覆盖**了第一个，因此第一个永远不会执行。

**前端影响**:
- 当没有训练模型时（`model_loaded=False`），走的是第二个 `_simulate_prediction`
- 由于两个版本中 `fault_probability` 的计算逻辑差异，**预测结果可能不一致**
- 第二个版本多了 `_harmonize_prediction` 调用，会产生"正常设备概率被压低"的行为，可能导致用户困惑

### 2. `_identify_component` 和 `_generate_recommendation` 方法也被定义了两次

**文件**: `utils/ml_utils.py`
**位置**: 第373行 & 第498行（`_identify_component`），第398行 & 第522行（`_generate_recommendation`）

**问题**: 完全相同功能的重复定义，第二个覆盖第一个。虽然功能相同，但这属于明显的代码错误。

**前端影响**: 功能本身没有差异，但这表明代码经历过不干净的修改/合并。

### 3. 故障处理页面引用了不存在的属性

**文件**: `blueprints/maintenance.py`
**位置**: 第462行

**问题**: `fault.resolve_time` 和 `fault.cost` 在 `FaultRecord` 模型中**不存在**：
```python
fault.resolve_time = datetime.now()  # FaultRecord 没有这个字段！
fault.cost = request.form.get('cost', type=float)  # FaultRecord 没有这个字段！
```

**前端影响**: 
- 点击"解决故障"时会抛出 **500 Internal Server Error**
- 维护员无法完成故障解决的流程，故障永远停留在处理中状态

### 4. 默认模型 (`fault_prediction_model.pkl`) 仅 ~911 bytes

**文件**: `models/predictive/fault_prediction_model.pkl`

**问题**: 
- `metrics.json` 显示默认模型准确率仅 **67.16%**
- 该文件仅 911 字节，说明这是一个很小的模型（可能是 LogisticRegression）
- RF 模型（194MB）准确率 71.44%，ET 模型（672MB）准确率 71.02%
- **但 MLModel 表中可能没有正确注册这些更好的模型**

**前端影响**:
- 预测结果准确率偏低（~67-71%），用户可能看到不准确的预测
- 如果 MLModel 表为空（初始化时没有插入），系统会使用默认的 `fault_prediction_model.pkl`
- 批量预测中"高风险设备"的判断阈值 80% 可能过高，导致几乎没有设备被标记为高风险

---

## 二、🟠 中等问题（功能受限或不完善）

### 5. `get_model_instance()` 每次调用都重新加载模型

**文件**: `utils/ml_utils.py` 第582-594行

**问题**: 每次预测API调用都会：
1. 查询数据库获取活跃模型
2. 从磁盘加载 `.pkl` 文件
3. RF 模型 194MB，ET 模型 672MB

**前端影响**:
- 单设备预测可能需要数秒到十几秒
- 批量预测（如4台设备）可能需要**超过30秒甚至1分钟**
- 前端 modal 显示"AI Analyzing..."，用户等待时间长，可能认为页面卡死
- 浏览器可能因为超时中断请求

### 6. `start.bat` 端口号写错

**文件**: `start.bat` 第48行

**问题**: `start.bat` 显示 `http://localhost:5000`，但 `app.py` 实际监听 `port=5011`

**前端影响**:
- 用户按启动脚本提示访问 5000 端口会看到空白页或连接失败

### 7. 批量预测缺少预测模型版本记录

**文件**: `blueprints/maintenance.py` 第547-576行

**问题**: `api_batch_predict` 中保存预测结果时没有传递 `model_version`：
```python
model.save_prediction_result(eq_id, r)  # 缺少 model_version 参数
```

**前端影响**: 
- 数据库中批量预测结果的 `model_version` 字段为空
- 无法追踪预测结果来自哪个模型版本，影响模型评估

### 8. `status_filter` 状态值不一致

**文件**: `blueprints/maintenance.py` 第395-398行

**问题**: 故障处理中状态值写成了 `'cancelled'` 和 `'closed'`，但 `FaultRecord` 模型的 `status` 可选值是 `'reported', 'assigned', 'in_progress', 'resolved', 'recurred'`

**前端影响**: 
- 任务取消后状态变为 `'cancelled'`，但任务筛选下拉框没有 `'cancelled'` 选项
- 维保仪表板统计 `completed` 状态任务，但取消的任务不会被统计

### 9. 管理员无法直接查看预测结果

**问题**: 
- 预测性维护的所有功能（监控、预测、诊断）只在 `maintenance_bp` 中，且需要 `@maintenance_required`
- 管理员虽然有 `admin_bp`，但管理员仪表板（`admin/dashboard.html`）没有展示预测性维护相关信息
- `admin/reports.html` 只有空的模板

**前端影响**: 
- 管理员无法看到故障预测汇总
- 管理员只能通过维保员角色间接了解预测结果
- 管理员的"数据报表"页面是空的

### 10. 历史趋势图表只展示温度

**文件**: `templates/maintenance/monitor.html` 第284-305行

**问题**: `viewHistory` 函数只绘制了温度折线图，没有展示振动、转速、电流等其他参数。

**前端影响**: 
- 用户点击"History"按钮只能看到温度趋势
- 无法全面了解设备运行状态的变化趋势
- 页面标题写"7d Trend"但实际展示的是168小时数据

---

## 三、🟡 一般问题（用户体验/代码质量）

### 11. 剩余寿命估算完全随机

**文件**: `utils/ml_utils.py` 第360-371行

**问题**: `_estimate_remaining_life` 使用 `np.random.randint` 生成剩余寿命数值，没有基于任何物理模型或衰减曲线。

**前端影响**:
- 同一设备连续两次预测可能得到差异巨大的剩余寿命（如一次500h，一次1200h）
- 用户看到不稳定的预测结果，降低对系统的信任

### 12. 模拟预测的随机性导致结果不稳定

**文件**: `utils/ml_utils.py` 第323-326行

**问题**: `fault_score += random.randint(-10, 10)` 加入了 ±10 的随机波动。

**前端影响**: 
- 同一设备在参数不变的情况下，每次刷新预测结果会变化
- 批量预测的排序结果不稳定

### 13. 监控页面 `refreshData()` 采用整页刷新

**文件**: `templates/maintenance/monitor.html` 第221-223行

**问题**: 点击"Refresh"按钮执行 `location.reload()`，重新加载整个页面。

**前端影响**: 
- 用户体验差（页面闪烁）
- 所有设备卡片的状态、展开状态都会重置
- 浪费带宽

### 14. 批量预测结果表格缺少设备名称

**文件**: `templates/maintenance/monitor.html` 第417-424行

**问题**: 批量预测结果只显示 `#${row.equipment_id}`，没有设备名称/编号。

**前端影响**: 
- 用户需要记住每个设备的ID号才能识别
- 实际使用中非常不友好

### 15. 缺少 CSRF 保护

**文件**: `app.py` 第109-112行

**问题**: `csrf_token()` 返回空字符串，所有 POST 请求没有 CSRF 保护。

**前端影响**: 
- 安全隐患（虽然这是毕设项目，但答辩时可能被指出）

### 16. 电压参数未充分利用

**文件**: `utils/ml_utils.py` 特征工程部分

**问题**: 监控数据有5个参数（温度、振动、转速、电流、电压），但特征计算中**完全没有使用电压**。

**前端影响**: 
- 电压异常无法被预测模型感知
- 如果设备电压异常（如供电不稳），预测系统无法给出预警

### 17. 异常上报的状态值不一致

**文件**: `blueprints/operator.py` 第231-235行

**问题**: `status_counts` 统计了 `'confirmed'`, `'processing'`, `'closed'` 等状态，但 `AnomalyReport` 模型只有 `'pending', 'processing', 'resolved'` 三个状态。

**前端影响**: 
- 仪表板统计的异常数量可能不准确
- `confirmed` 和 `closed` 永远为0

### 18. 操作员仪表板尝试导入不存在的 Announcement 模型

**文件**: `blueprints/operator.py` 第47-50行

**问题**: `from database.models import Announcement` 会失败，但被 try/except 捕获。

**前端影响**: 
- 每次加载操作员仪表板都会有一个无效的 ImportError
- 虽然不影响功能，但代码不整洁

---

## 四、📊 问题对前端页面的综合影响总结

| 页面 | 受影响程度 | 主要问题 |
|------|-----------|----------|
| **设备监控 (monitor.html)** | 🔴 严重 | 模型加载慢导致长时间等待；批量预测结果缺设备名；历史只展示温度 |
| **预测弹窗** | 🟠 中等 | 随机性导致结果不稳定；剩余寿命完全随机 |
| **故障处理 (fault_handle.html)** | 🔴 严重 | 解决故障500错误 |
| **批量预测** | 🟠 中等 | 模型加载慢；排序不稳定 |
| **维护员仪表板 (dashboard.html)** | 🟡 一般 | 取消状态的任务无法筛选 |
| **管理员仪表板** | 🟠 中等 | 缺少预测结果展示 |
| **管理员报表页** | 🔴 严重 | 页面内容为空 |
| **模型管理 (ml.html)** | 🟡 一般 | 功能正常但缺少训练功能 |
| **操作员仪表板** | 🟡 一般 | 异常统计数字不准确 |

---

## 五、🔧 建议修复优先级

1. **P0 (立即修复)**: 
   - 删除 `ml_utils.py` 中重复的方法定义
   - 修复 `maintenance.py` 中 `fault.resolve_time` 和 `fault.cost` 不存在的字段
   
2. **P1 (尽快修复)**:
   - 为 `get_model_instance()` 添加模型缓存，避免重复加载
   - 修复 `start.bat` 端口号
   - 在批量预测表格中添加设备名称
   - 为管理员仪表板添加预测结果概览

3. **P2 (优化改进)**:
   - 用确定性算法替代随机剩余寿命估算
   - 历史趋势图增加多参数展示
   - 监控页面改为 AJAX 局部刷新
   - 完善管理员报表页面
