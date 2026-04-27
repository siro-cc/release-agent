# K8s 发布助手 Agent 设计文档

## 1. 项目目标

本项目实现一个 K8s 发布助手 Agent，用于根据用户输入生成安全、可审计、可回滚的发布计划。

第 7 周阶段只实现 dry-run 发布规划，不执行真实发布动作。

## 2. 适用场景

用户输入类似：

- 把 user-service 发布到 test，镜像 tag 是 nginx:1.26
- 帮我检查这个版本是否能发布
- 这个发布有没有风险？
- 如果发布失败，应该怎么回滚？

Agent 输出：

- 发布对象
- 当前状态
- 变更项
- 风险检查
- 建议步骤
- 回滚方案
- 是否需要人工确认

## 3. 当前边界

当前只允许操作：

- dev
- test

明确禁止：

- prod
- 真实生产集群
- 未经确认的 apply
- 未经确认的 rollback
- 使用 latest tag 发布

## 4. 本地环境

使用 kind 创建本地 K8s 集群。

环境包含：

- namespace: dev
- namespace: test
- Deployment: user-service
- Service: user-service

## 5. 工具设计

### get_deployment

读取 Deployment 当前状态。

### get_rollout_status

查询 Deployment rollout 状态。

### diff_manifest

比较当前状态和目标 manifest 差异。

### validate_image_tag

校验镜像 tag 是否允许发布。

### generate_release_plan

根据用户发布请求、当前部署状态、镜像校验结果和 manifest diff，生成 dry-run 发布计划。

## 6. Agent 决策流程

```text
用户发布请求
  ↓
解析发布对象、环境、镜像 tag
  ↓
校验 namespace 是否允许
  ↓
调用 validate_image_tag
  ↓
调用 get_deployment
  ↓
调用 diff_manifest
  ↓
生成 dry-run release plan
  ↓
输出风险、步骤、回滚方案、是否需要人工确认